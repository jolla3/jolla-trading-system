//+------------------------------------------------------------------+
//| AccountProtection.mqh                                               |
//| Rulebook Sec 64-68. Revised per V20_IMPLEMENTATION_AUDIT.md #21,     |
//| #22, #23, #28.                                                        |
//|                                                                        |
//| STEP 1 (Phase 4): Account-level persistent protection state.         |
//| Peak, daily stop, drawdown stop, streak, cooldown survive Init/      |
//| restart and are shared by all V20 charts with same login+server+magic|
//| Fix #21/#22: MaxDrawdown uses persistent high-water-mark.            |
//| Fix #23/#28: day rollover compares full (year, month, day).          |
//+------------------------------------------------------------------+
#ifndef V20_ACCOUNT_PROTECTION_MQH
#define V20_ACCOUNT_PROTECTION_MQH

#include "../Config/V20Config.mqh"

//--- Schema
#define V20_AP_SCHEMA_VERSION 1

//--- In-memory account protection state (shared semantics; disk is authority)
double   g_ap_day_start_balance = 0;
int      g_ap_current_year  = -1;
int      g_ap_current_month = -1;
int      g_ap_current_day   = -1;

double   g_ap_peak_equity_all_time = 0;

int      g_ap_consecutive_losses = 0;
datetime g_ap_last_loss_time     = 0;
datetime g_ap_last_win_time      = 0;
datetime g_ap_cooldown_until     = 0; // derived from last_loss + minutes; also persisted

bool     g_ap_daily_stopped      = false;
bool     g_ap_drawdown_stopped   = false;

//--- Persistence control
bool     g_ap_state_loaded       = false;
bool     g_ap_state_valid        = false; // false => conservative: still operate with memory but log
bool     g_ap_bootstrap          = false; // true only when first-ever file created this session
string   g_ap_state_path         = "";

//--- Session identity: g_ap_* memory is valid ONLY for this bound identity
long     g_ap_session_login      = 0;
string   g_ap_session_server     = "";
ulong    g_ap_session_magic      = 0;
bool     g_ap_session_bound      = false;

// Save-throttle statics (module-level so ResetMemory can clear them)
datetime g_ap_last_save_log      = 0;
double   g_ap_last_saved_peak    = 0;

// One-shot guard for InpAccountProtectionResetState (per EA instance)
bool     g_ap_reset_applied_this_instance = false;

//+------------------------------------------------------------------+
//| Sanitize server string for filenames                               |
//+------------------------------------------------------------------+
string AccountProtection_SanitizeServer(const string server)
  {
   string safe_server = server;
   StringReplace(safe_server, " ", "_");
   StringReplace(safe_server, "\\", "_");
   StringReplace(safe_server, "/", "_");
   StringReplace(safe_server, ":", "_");
   return safe_server;
  }

//+------------------------------------------------------------------+
//| State filename — SESSION identity when bound, else LIVE AccountInfo|
//+------------------------------------------------------------------+
string AccountProtection_StateFileName()
  {
   long  login;
   string server;
   ulong magic;
   if(g_ap_session_bound)
     {
      login  = g_ap_session_login;
      server = g_ap_session_server;
      magic  = g_ap_session_magic;
     }
   else
     {
      login  = AccountInfoInteger(ACCOUNT_LOGIN);
      server = AccountInfoString(ACCOUNT_SERVER);
      magic  = InpMagicNumber;
     }
   string safe_server = AccountProtection_SanitizeServer(server);
   return StringFormat("V20_AP_%d_%s_%llu.state", (int)login, safe_server, magic);
  }

//+------------------------------------------------------------------+
//| Full account-bound memory reset (new identity / pre-bootstrap)     |
//+------------------------------------------------------------------+
void AccountProtection_ResetMemory()
  {
   g_ap_peak_equity_all_time = 0;
   g_ap_day_start_balance    = 0;
   g_ap_daily_stopped        = false;
   g_ap_drawdown_stopped     = false;
   g_ap_consecutive_losses   = 0;
   g_ap_last_loss_time       = 0;
   g_ap_last_win_time        = 0;
   g_ap_cooldown_until       = 0;
   g_ap_current_year         = -1;
   g_ap_current_month        = -1;
   g_ap_current_day          = -1;
   g_ap_state_valid          = false;
   g_ap_bootstrap            = false;
   g_ap_state_loaded         = false;
   g_ap_state_path           = "";
   g_ap_last_save_log        = 0;
   g_ap_last_saved_peak      = 0;
  }

//+------------------------------------------------------------------+
//| Simple integrity marker (not cryptographic)                        |
//+------------------------------------------------------------------+
string AccountProtection_IntegrityMarker()
  {
   // Deterministic string of critical fields — use SESSION identity when bound
   long   id_login  = g_ap_session_bound ? g_ap_session_login  : AccountInfoInteger(ACCOUNT_LOGIN);
   string id_server = g_ap_session_bound ? g_ap_session_server : AccountInfoString(ACCOUNT_SERVER);
   ulong  id_magic  = g_ap_session_bound ? g_ap_session_magic  : InpMagicNumber;
   string s = IntegerToString(V20_AP_SCHEMA_VERSION) + "|" +
              IntegerToString((int)id_login) + "|" +
              id_server + "|" +
              IntegerToString((int)id_magic) + "|" +
              DoubleToString(g_ap_peak_equity_all_time, 2) + "|" +
              DoubleToString(g_ap_day_start_balance, 2) + "|" +
              IntegerToString(g_ap_current_year) + "-" +
              IntegerToString(g_ap_current_month) + "-" +
              IntegerToString(g_ap_current_day) + "|" +
              (g_ap_daily_stopped ? "1" : "0") + "|" +
              (g_ap_drawdown_stopped ? "1" : "0") + "|" +
              IntegerToString(g_ap_consecutive_losses) + "|" +
              IntegerToString((int)g_ap_last_loss_time) + "|" +
              IntegerToString((int)g_ap_cooldown_until);
   // Lightweight checksum: sum of character codes
   int sum = 0;
   int n = StringLen(s);
   for(int i = 0; i < n; i++)
      sum += (int)StringGetCharacter(s, i);
   return IntegerToString(sum) + ":" + IntegerToString(n);
  }

//+------------------------------------------------------------------+
//| Best-effort exclusive write lock (COMMON folder).                  |
//| MQL5 has no true OS mutex; we use lock file with retry.            |
//| Limitation documented: not perfect under extreme concurrent write. |
//+------------------------------------------------------------------+
bool AccountProtection_AcquireLock(const int max_retries = 20)
  {
   string lock_name = AccountProtection_StateFileName() + ".lock";
   for(int i = 0; i < max_retries; i++)
     {
      // Exclusive create: if file exists, open for write may still succeed on MQL5;
      // use FILE_REWRITE only when we own. Prefer create-new pattern via missing file.
      if(!FileIsExist(lock_name, FILE_COMMON))
        {
         int h = FileOpen(lock_name, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
         if(h != INVALID_HANDLE)
           {
            FileWriteString(h, IntegerToString((int)ChartID()) + "|" +
                            IntegerToString((int)TimeCurrent()) + "\n");
            FileClose(h);
            return true;
           }
        }
      else
        {
         // Stale lock recovery: if lock older than 10 seconds, remove
         int h = FileOpen(lock_name, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
         if(h != INVALID_HANDLE)
           {
            string line = FileReadString(h);
            FileClose(h);
            int sep = StringFind(line, "|");
            int ts = 0;
            if(sep >= 0)
               ts = (int)StringToInteger(StringSubstr(line, sep + 1));
            if(ts > 0 && (TimeCurrent() - ts) > 10)
              {
               FileDelete(lock_name, FILE_COMMON);
               continue;
              }
           }
        }
      Sleep(50);
     }
   return false;
  }

void AccountProtection_ReleaseLock()
  {
   string lock_name = AccountProtection_StateFileName() + ".lock";
   if(FileIsExist(lock_name, FILE_COMMON))
      FileDelete(lock_name, FILE_COMMON);
  }

//+------------------------------------------------------------------+
//| Save current in-memory state to COMMON folder (atomic-ish).        |
//| Write temp then replace. MQL5 cannot guarantee full OS atomicity.  |
//+------------------------------------------------------------------+
bool AccountProtection_Save()
  {
   if(!g_ap_state_valid && !g_ap_bootstrap)
     {
      // Do not overwrite a rejected/corrupt scenario with fresh defaults
      return false;
     }

   // I2/I3: never write if live account identity differs from bound session
   if(!g_ap_session_bound)
     {
      Print("[V20][ACCOUNT_STATE_SAVE_SKIP] session_not_bound");
      return false;
     }
   long   live_login  = AccountInfoInteger(ACCOUNT_LOGIN);
   string live_server = AccountInfoString(ACCOUNT_SERVER);
   ulong  live_magic  = InpMagicNumber;
   if(live_login != g_ap_session_login ||
      live_server != g_ap_session_server ||
      live_magic  != g_ap_session_magic)
     {
      Print("[V20][ACCOUNT_STATE_SAVE_SKIP] identity_mismatch",
            " | session_login=", g_ap_session_login,
            " | session_server=", g_ap_session_server,
            " | session_magic=", g_ap_session_magic,
            " | live_login=", live_login,
            " | live_server=", live_server,
            " | live_magic=", live_magic);
      return false;
     }

   bool locked = AccountProtection_AcquireLock();
   if(!locked)
     {
      Print("[V20][ACCOUNT_STATE_SAVE] lock failed | path=", AccountProtection_StateFileName());
      return false;
     }

   string path = AccountProtection_StateFileName(); // session-based when bound
   string tmp  = path + ".tmp";
   string integrity = AccountProtection_IntegrityMarker();

   int h = FileOpen(tmp, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE)
     {
      Print("[V20][ACCOUNT_STATE_SAVE] cannot open temp | err=", GetLastError());
      AccountProtection_ReleaseLock();
      return false;
     }

   FileWriteString(h, "schema_version=" + IntegerToString(V20_AP_SCHEMA_VERSION) + "\n");
   FileWriteString(h, "account_login=" + IntegerToString((int)g_ap_session_login) + "\n");
   FileWriteString(h, "server=" + g_ap_session_server + "\n");
   FileWriteString(h, "magic=" + IntegerToString((int)g_ap_session_magic) + "\n");
   FileWriteString(h, "peak_equity=" + DoubleToString(g_ap_peak_equity_all_time, 2) + "\n");
   FileWriteString(h, "daily_start_balance=" + DoubleToString(g_ap_day_start_balance, 2) + "\n");
   FileWriteString(h, "day_year=" + IntegerToString(g_ap_current_year) + "\n");
   FileWriteString(h, "day_month=" + IntegerToString(g_ap_current_month) + "\n");
   FileWriteString(h, "day_day=" + IntegerToString(g_ap_current_day) + "\n");
   FileWriteString(h, "daily_stopped=" + (g_ap_daily_stopped ? "1" : "0") + "\n");
   FileWriteString(h, "drawdown_stopped=" + (g_ap_drawdown_stopped ? "1" : "0") + "\n");
   FileWriteString(h, "consecutive_losses=" + IntegerToString(g_ap_consecutive_losses) + "\n");
   FileWriteString(h, "last_loss_time=" + IntegerToString((int)g_ap_last_loss_time) + "\n");
   FileWriteString(h, "last_win_time=" + IntegerToString((int)g_ap_last_win_time) + "\n");
   FileWriteString(h, "cooldown_until=" + IntegerToString((int)g_ap_cooldown_until) + "\n");
   FileWriteString(h, "updated_at=" + IntegerToString((int)TimeCurrent()) + "\n");
   FileWriteString(h, "integrity=" + integrity + "\n");
   FileClose(h);

   // Replace: delete old then move temp (best-effort atomicity under MQL5)
   if(FileIsExist(path, FILE_COMMON))
      FileDelete(path, FILE_COMMON);
   // Re-open temp content into final (FileMove may not exist on all builds)
   int src = FileOpen(tmp, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   int dst = FileOpen(path, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(src == INVALID_HANDLE || dst == INVALID_HANDLE)
     {
      Print("[V20][ACCOUNT_STATE_SAVE] replace failed | err=", GetLastError());
      if(src != INVALID_HANDLE) FileClose(src);
      if(dst != INVALID_HANDLE) FileClose(dst);
      AccountProtection_ReleaseLock();
      return false;
     }
   while(!FileIsEnding(src))
     {
      string line = FileReadString(src);
      FileWriteString(dst, line + "\n");
     }
   FileClose(src);
   FileClose(dst);
   FileDelete(tmp, FILE_COMMON);

   AccountProtection_ReleaseLock();

   if(TimeCurrent() - g_ap_last_save_log >= 60 || g_ap_bootstrap)
     {
      Print("[V20][ACCOUNT_STATE_SAVE] ok",
            " | login=", g_ap_session_login,
            " | server=", g_ap_session_server,
            " | magic=", g_ap_session_magic,
            " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2),
            " | daily_stopped=", (g_ap_daily_stopped ? "Y" : "N"),
            " | drawdown_stopped=", (g_ap_drawdown_stopped ? "Y" : "N"),
            " | streak=", g_ap_consecutive_losses,
            " | schema=", V20_AP_SCHEMA_VERSION);
      g_ap_last_save_log = TimeCurrent();
     }
   return true;
  }

//+------------------------------------------------------------------+
//| Parse key=value line                                               |
//+------------------------------------------------------------------+
bool AccountProtection_ParseKV(const string line, string &key, string &val)
  {
   int eq = StringFind(line, "=");
   if(eq <= 0) return false;
   key = StringSubstr(line, 0, eq);
   val = StringSubstr(line, eq + 1);
   StringTrimLeft(key); StringTrimRight(key);
   StringTrimLeft(val); StringTrimRight(val);
   return true;
  }

//+------------------------------------------------------------------+
//| Load persistent state. Returns true if restored successfully.      |
//+------------------------------------------------------------------+
bool AccountProtection_Load()
  {
   // Memory must already be clean for this session (Init calls ResetMemory first).
   g_ap_state_path = AccountProtection_StateFileName();
   g_ap_state_loaded = true;
   g_ap_state_valid = false;
   g_ap_bootstrap = false;

   if(!FileIsExist(g_ap_state_path, FILE_COMMON))
     {
      Print("[V20][ACCOUNT_STATE_MISSING] path=", g_ap_state_path,
            " | FIRST-EVER BOOTSTRAP using current account equity/balance");
      // Clean bootstrap from CURRENT account only (ResetMemory already cleared prior account)
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      g_ap_day_start_balance    = AccountInfoDouble(ACCOUNT_BALANCE);
      g_ap_peak_equity_all_time = equity;
      g_ap_current_year = -1; g_ap_current_month = -1; g_ap_current_day = -1;
      g_ap_consecutive_losses = 0;
      g_ap_last_loss_time = 0;
      g_ap_last_win_time = 0;
      g_ap_cooldown_until = 0;
      g_ap_daily_stopped = false;
      g_ap_drawdown_stopped = false;
      g_ap_bootstrap = true;
      g_ap_state_valid = true;
      AccountProtection_Save();
      Print("[V20][ACCOUNT_STATE_RESTORED] bootstrap",
            " | login=", g_ap_session_login,
            " | server=", g_ap_session_server,
            " | magic=", g_ap_session_magic,
            " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2));
      return true;
     }

   int h = FileOpen(g_ap_state_path, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE)
     {
      Print("[V20][ACCOUNT_STATE_CORRUPT] cannot open | path=", g_ap_state_path, " | err=", GetLastError());
      return false;
     }

   int schema = -1;
   long file_login = -1;
   string file_server = "";
   int file_magic = -1;
   double peak = 0, daily_start = 0;
   int y = -1, m = -1, d = -1;
   bool daily_stop = false, dd_stop = false;
   int streak = 0;
   datetime last_loss = 0, last_win = 0, cd_until = 0;
   string integrity = "";
   bool got_peak = false, got_integrity = false;

   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      if(StringLen(line) == 0) continue;
      string key, val;
      if(!AccountProtection_ParseKV(line, key, val)) continue;

      if(key == "schema_version") schema = (int)StringToInteger(val);
      else if(key == "account_login") file_login = (long)StringToInteger(val);
      else if(key == "server") file_server = val;
      else if(key == "magic") file_magic = (int)StringToInteger(val);
      else if(key == "peak_equity") { peak = StringToDouble(val); got_peak = true; }
      else if(key == "daily_start_balance") daily_start = StringToDouble(val);
      else if(key == "day_year") y = (int)StringToInteger(val);
      else if(key == "day_month") m = (int)StringToInteger(val);
      else if(key == "day_day") d = (int)StringToInteger(val);
      else if(key == "daily_stopped") daily_stop = (val == "1" || val == "true");
      else if(key == "drawdown_stopped") dd_stop = (val == "1" || val == "true");
      else if(key == "consecutive_losses") streak = (int)StringToInteger(val);
      else if(key == "last_loss_time") last_loss = (datetime)StringToInteger(val);
      else if(key == "last_win_time") last_win = (datetime)StringToInteger(val);
      else if(key == "cooldown_until") cd_until = (datetime)StringToInteger(val);
      else if(key == "integrity") { integrity = val; got_integrity = true; }
     }
   FileClose(h);

   // Schema
   if(schema != V20_AP_SCHEMA_VERSION)
     {
      Print("[V20][ACCOUNT_STATE_SCHEMA_UNSUPPORTED] file=", schema,
            " supported=", V20_AP_SCHEMA_VERSION, " | path=", g_ap_state_path);
      return false;
     }

   // Identity
   long cur_login = AccountInfoInteger(ACCOUNT_LOGIN);
   string cur_server = AccountInfoString(ACCOUNT_SERVER);
   if(file_login != cur_login || file_server != cur_server || (ulong)file_magic != InpMagicNumber)
     {
      Print("[V20][ACCOUNT_STATE_IDENTITY_MISMATCH]",
            " | file_login=", file_login, " cur=", cur_login,
            " | file_server=", file_server, " cur=", cur_server,
            " | file_magic=", file_magic, " cur=", (int)InpMagicNumber);
      return false;
     }

   if(!got_peak || peak <= 0)
     {
      Print("[V20][ACCOUNT_STATE_CORRUPT] missing/invalid peak_equity | path=", g_ap_state_path);
      return false;
     }

   // Apply to memory
   g_ap_peak_equity_all_time = peak;
   g_ap_day_start_balance    = daily_start;
   g_ap_current_year         = y;
   g_ap_current_month        = m;
   g_ap_current_day          = d;
   g_ap_daily_stopped        = daily_stop;
   g_ap_drawdown_stopped     = dd_stop;
   g_ap_consecutive_losses   = streak;
   g_ap_last_loss_time       = last_loss;
   g_ap_last_win_time        = last_win;
   g_ap_cooldown_until       = cd_until;
   g_ap_state_valid          = true;

   // Integrity check (warn if mismatch but fields parsed — do not wipe)
   string expect = AccountProtection_IntegrityMarker();
   if(got_integrity && integrity != expect)
     {
      // Marker depends on live server string etc.; log but keep loaded values
      Print("[V20][ACCOUNT_STATE_LOAD] integrity marker differs (non-fatal after field parse)",
            " | file=", integrity, " | recomputed=", expect);
     }

   Print("[V20][ACCOUNT_STATE_LOAD] ok",
         " | login=", cur_login,
         " | server=", cur_server,
         " | magic=", InpMagicNumber,
         " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2),
         " | daily_start=", DoubleToString(g_ap_day_start_balance, 2),
         " | daily_stopped=", (g_ap_daily_stopped ? "Y" : "N"),
         " | drawdown_stopped=", (g_ap_drawdown_stopped ? "Y" : "N"),
         " | streak=", g_ap_consecutive_losses,
         " | cooldown_until=", (int)g_ap_cooldown_until,
         " | schema=", schema);

   Print("[V20][ACCOUNT_STATE_RESTORED]",
         " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2),
         " | daily_stopped=", (g_ap_daily_stopped ? "Y" : "N"),
         " | drawdown_stopped=", (g_ap_drawdown_stopped ? "Y" : "N"),
         " | streak=", g_ap_consecutive_losses);

   return true;
  }

//+------------------------------------------------------------------+
//| Explicit opt-in AP state reset for CURRENT bound session only.     |
//| Requires InpAccountProtectionResetState=true; one-shot per instance.|
//| Does NOT change protection limits — only clears persisted baseline.|
//+------------------------------------------------------------------+
bool AccountProtection_ManualResetState()
  {
   if(g_ap_reset_applied_this_instance)
     {
      Print("[V20][ACCOUNT_STATE_RESET_ALREADY_APPLIED]");
      return false;
     }

   if(!g_ap_session_bound)
     {
      Print("[V20][ACCOUNT_STATE_RESET_SKIP] session_not_bound");
      return false;
     }

   long   live_login  = AccountInfoInteger(ACCOUNT_LOGIN);
   string live_server = AccountInfoString(ACCOUNT_SERVER);
   ulong  live_magic  = InpMagicNumber;
   if(live_login != g_ap_session_login ||
      live_server != g_ap_session_server ||
      live_magic  != g_ap_session_magic)
     {
      Print("[V20][ACCOUNT_STATE_RESET_SKIP] identity_mismatch",
            " | session_login=", g_ap_session_login,
            " | session_server=", g_ap_session_server,
            " | session_magic=", (long)g_ap_session_magic,
            " | live_login=", live_login,
            " | live_server=", live_server,
            " | live_magic=", (long)live_magic);
      return false;
     }

   // Capture old state for audit (from memory after Load)
   double old_peak   = g_ap_peak_equity_all_time;
   double old_daily  = g_ap_day_start_balance;
   bool   old_dstop  = g_ap_daily_stopped;
   bool   old_ddstop = g_ap_drawdown_stopped;
   int    old_streak = g_ap_consecutive_losses;

   Print("[V20][ACCOUNT_STATE_RESET_BEGIN]",
         " | login=", g_ap_session_login,
         " | server=", g_ap_session_server,
         " | magic=", (long)g_ap_session_magic,
         " | path=", g_ap_state_path,
         " | old_peak=", DoubleToString(old_peak, 2),
         " | old_daily_start=", DoubleToString(old_daily, 2),
         " | old_daily_stopped=", (old_dstop ? "Y" : "N"),
         " | old_drawdown_stopped=", (old_ddstop ? "Y" : "N"),
         " | old_streak=", old_streak);

   // Full clean of account-bound fields (keeps session bind)
   g_ap_peak_equity_all_time = 0;
   g_ap_day_start_balance    = 0;
   g_ap_daily_stopped        = false;
   g_ap_drawdown_stopped     = false;
   g_ap_consecutive_losses   = 0;
   g_ap_last_loss_time       = 0;
   g_ap_last_win_time        = 0;
   g_ap_cooldown_until       = 0;
   g_ap_current_year         = -1;
   g_ap_current_month        = -1;
   g_ap_current_day          = -1;
   g_ap_last_save_log        = 0;
   g_ap_last_saved_peak      = 0;
   g_ap_state_loaded         = true;
   g_ap_bootstrap            = true; // allow Save path for clean baseline
   g_ap_state_valid          = true;

   // Bootstrap from CURRENT account only
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   g_ap_peak_equity_all_time = equity;
   g_ap_day_start_balance    = balance;

   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   g_ap_current_year  = dt.year;
   g_ap_current_month = dt.mon;
   g_ap_current_day   = dt.day;

   // Persist via existing atomic Save (session identity guard still applies)
   if(!AccountProtection_Save())
     {
      Print("[V20][ACCOUNT_STATE_RESET_FAILED] Save failed — disk state NOT replaced; leaving memory clean but state_valid may block further writes");
      g_ap_state_valid = false;
      g_ap_bootstrap   = false;
      g_ap_reset_applied_this_instance = true; // still one-shot; do not retry spam
      return false;
     }

   g_ap_bootstrap = false; // subsequent saves use state_valid path
   g_ap_reset_applied_this_instance = true;

   Print("[V20][ACCOUNT_STATE_RESET_COMPLETE]",
         " | login=", g_ap_session_login,
         " | server=", g_ap_session_server,
         " | magic=", (long)g_ap_session_magic,
         " | new_peak=", DoubleToString(g_ap_peak_equity_all_time, 2),
         " | new_daily_start=", DoubleToString(g_ap_day_start_balance, 2),
         " | daily_stopped=N",
         " | drawdown_stopped=N",
         " | streak=0");
   return true;
  }

//+------------------------------------------------------------------+
//| Init: LOAD persistent state — never wipe valid account state.      |
//| Optional one-shot reset only if InpAccountProtectionResetState.    |
//+------------------------------------------------------------------+
void AccountProtection_Init()
  {
   // Bind session identity to LIVE account at Init, then clean memory before Load.
   // Prevents prior-account g_ap_* from surviving into a new account session.
   g_ap_session_login  = AccountInfoInteger(ACCOUNT_LOGIN);
   g_ap_session_server = AccountInfoString(ACCOUNT_SERVER);
   g_ap_session_magic  = InpMagicNumber;
   g_ap_session_bound  = true;
   g_ap_reset_applied_this_instance = false;

   AccountProtection_ResetMemory();
   g_ap_state_path = AccountProtection_StateFileName();

   Print("[V20][ACCOUNT_STATE_BIND]",
         " | login=", g_ap_session_login,
         " | server=", g_ap_session_server,
         " | magic=", g_ap_session_magic,
         " | path=", g_ap_state_path);

   // Load from COMMON; bootstrap only if file missing (uses current equity only)
   if(!AccountProtection_Load())
     {
      // Corrupt / identity / schema failure: do NOT overwrite file with defaults.
      // CLEAN session defaults from CURRENT account only — never MathMax with prior peak.
      Print("[V20][ACCOUNT_STATE_LOAD] failed — clean session defaults; disk state preserved");
      AccountProtection_ResetMemory();
      double equity = AccountInfoDouble(ACCOUNT_EQUITY);
      g_ap_peak_equity_all_time = equity;
      g_ap_day_start_balance    = AccountInfoDouble(ACCOUNT_BALANCE);
      g_ap_state_valid = false; // blocks Save from wiping disk
      // Session remains bound so a later successful recovery path is identity-safe
     }

   // Explicit opt-in reset AFTER load so audit can show old vs new values
   if(InpAccountProtectionResetState)
      AccountProtection_ManualResetState();

   Print("[V20][ACCOUNT_PROTECTION_READY]",
         " | login=", g_ap_session_login,
         " | server=", g_ap_session_server,
         " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2),
         " | daily_start=", DoubleToString(g_ap_day_start_balance, 2),
         " | daily_stopped=", (g_ap_daily_stopped ? "Y" : "N"),
         " | drawdown_stopped=", (g_ap_drawdown_stopped ? "Y" : "N"),
         " | streak=", g_ap_consecutive_losses);
  }

//+------------------------------------------------------------------+
//| Persist helper after mutations                                     |
//+------------------------------------------------------------------+
void AccountProtection_PersistIfValid()
  {
   if(g_ap_state_valid || g_ap_bootstrap)
      AccountProtection_Save();
  }

//+------------------------------------------------------------------+
//| Must be called every tick/timer before evaluating entries.         |
//+------------------------------------------------------------------+
bool AccountProtection_CheckDailyLimits()
  {
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   // Audit #23/#28: compare full date, not day-of-month alone.
   if(dt.year != g_ap_current_year || dt.mon != g_ap_current_month || dt.day != g_ap_current_day)
     {
      g_ap_current_year  = dt.year;
      g_ap_current_month = dt.mon;
      g_ap_current_day   = dt.day;
      g_ap_day_start_balance = AccountInfoDouble(ACCOUNT_BALANCE);
      g_ap_daily_stopped     = false;
      g_ap_consecutive_losses = 0;
      g_ap_last_loss_time     = 0;
      g_ap_cooldown_until     = 0;
      // Peak is NOT reset on day change
      Print("[V20][ACCOUNT_STATE_DAILY_ROLLOVER] New trading day - daily counters reset (peak NOT reset)",
            " | peak=", DoubleToString(g_ap_peak_equity_all_time, 2));
      Print("[V20][RISK] New trading day - daily counters reset (max-drawdown high-water-mark NOT reset)");
      AccountProtection_PersistIfValid();
     }

   //--- Persistent, account-level max-drawdown check (Audit #21/#22) ---
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   g_ap_peak_equity_all_time = MathMax(g_ap_peak_equity_all_time, equity);

   if(!g_ap_drawdown_stopped)
     {
      if(g_ap_peak_equity_all_time > 0)
        {
         double drawdown_pct = (g_ap_peak_equity_all_time - equity) / g_ap_peak_equity_all_time * 100.0;
         if(drawdown_pct >= InpMaxDrawdownPercent)
           {
            Print("[V20][RISK] MAX ACCOUNT DRAWDOWN STOP | ", DoubleToString(drawdown_pct, 2), "% >= ", InpMaxDrawdownPercent,
                  "% (persistent high-water-mark, does not reset daily)");
            g_ap_drawdown_stopped = true;
            AccountProtection_PersistIfValid();
           }
        }
     }
   if(g_ap_drawdown_stopped) return false;

   //--- Daily loss limit (legitimately resets each day) ---
   if(g_ap_daily_stopped) return false;

   if(g_ap_day_start_balance > 0)
     {
      double daily_loss_pct = (g_ap_day_start_balance - equity) / g_ap_day_start_balance * 100.0;
      if(daily_loss_pct >= InpDailyLossLimitPercent)
        {
         Print("[V20][RISK] DAILY LOSS LIMIT STOP | ", DoubleToString(daily_loss_pct, 2), "% >= ", InpDailyLossLimitPercent, "%");
         g_ap_daily_stopped = true;
         AccountProtection_PersistIfValid();
         return false;
        }
     }

   if(g_ap_consecutive_losses >= InpMaxConsecutiveLosses)
     {
      Print("[V20][RISK] MAX CONSECUTIVE LOSSES STOP | ", g_ap_consecutive_losses, " >= ", InpMaxConsecutiveLosses);
      g_ap_daily_stopped = true;
      AccountProtection_PersistIfValid();
      return false;
     }

   // Persist peak updates occasionally (throttled; static reset on account bind)
   if(g_ap_peak_equity_all_time > g_ap_last_saved_peak + 1.0)
     {
      g_ap_last_saved_peak = g_ap_peak_equity_all_time;
      AccountProtection_PersistIfValid();
     }

   return true;
  }

int AccountProtection_CooldownMinutes()
  {
   if(g_ap_consecutive_losses <= 0) return 0;
   if(g_ap_consecutive_losses == 1) return InpCooldownAfter1LossMinutes;
   if(g_ap_consecutive_losses == 2) return InpCooldownAfter2LossMinutes;
   return InpCooldownAfter3PlusLossMin;
  }

bool AccountProtection_InCooldown()
  {
   // Prefer absolute cooldown_until when set; else derive from last_loss_time
   if(g_ap_cooldown_until > 0 && TimeCurrent() < g_ap_cooldown_until)
     {
      static datetime last_print = 0;
      if((int)(TimeCurrent() - last_print) > 30)
        {
         Print("[V20][RISK] Cooldown active | streak=", g_ap_consecutive_losses,
               " | ", (int)(g_ap_cooldown_until - TimeCurrent()), "s remaining");
         last_print = TimeCurrent();
        }
      return true;
     }

   int cd_minutes = AccountProtection_CooldownMinutes();
   if(cd_minutes <= 0) return false;
   if(g_ap_last_loss_time <= 0) return false;
   int elapsed_sec = (int)(TimeCurrent() - g_ap_last_loss_time);
   bool in_cd = elapsed_sec < cd_minutes * 60;
   if(in_cd)
     {
      static datetime last_print2 = 0;
      if((int)(TimeCurrent() - last_print2) > 30)
        {
         Print("[V20][RISK] Cooldown active | streak=", g_ap_consecutive_losses,
               " | ", (cd_minutes * 60 - elapsed_sec), "s remaining");
         last_print2 = TimeCurrent();
        }
     }
   return in_cd;
  }

double AccountProtection_RiskMultiplier()
  {
   if(g_ap_consecutive_losses >= 2) return InpRiskMultAfter2Losses;
   return 1.0;
  }

//+------------------------------------------------------------------+
//| Called from OnTradeTransaction when a V20 trade closes.            |
//+------------------------------------------------------------------+
void AccountProtection_RegisterTradeClosed(const double profit)
  {
   if(profit < 0)
     {
      g_ap_consecutive_losses++;
      g_ap_last_loss_time = TimeCurrent();
      int cd_min = AccountProtection_CooldownMinutes();
      g_ap_cooldown_until = g_ap_last_loss_time + cd_min * 60;
      Print("[V20][RISK] Loss registered | consecutive=", g_ap_consecutive_losses, "/", InpMaxConsecutiveLosses);
      Print("[V20][ACCOUNT_STATE_UPDATE] loss | streak=", g_ap_consecutive_losses,
            " | cooldown_until=", (int)g_ap_cooldown_until);
     }
   else if(profit > 0)
     {
      g_ap_consecutive_losses = 0;
      g_ap_last_win_time      = TimeCurrent();
      g_ap_cooldown_until     = 0;
      Print("[V20][RISK] Win registered | streak reset");
      Print("[V20][ACCOUNT_STATE_UPDATE] win | streak=0");
     }
   AccountProtection_PersistIfValid();
  }

//+------------------------------------------------------------------+
//| Explicit save on Deinit so latest flags are on disk                |
//+------------------------------------------------------------------+
void AccountProtection_Deinit()
  {
   AccountProtection_PersistIfValid();
  }

#endif // V20_ACCOUNT_PROTECTION_MQH
