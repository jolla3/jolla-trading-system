//+------------------------------------------------------------------+
//| AccountRiskGovernor.mqh                                             |
//| Account-global V20 open + reserved risk coordination.              |
//| STEP 2: aggregate 1.0% / same-symbol 0.5% of equity.               |
//| Does NOT size lots; does NOT manage trailing/exits.                |
//+------------------------------------------------------------------+
#ifndef V20_ACCOUNT_RISK_GOVERNOR_MQH
#define V20_ACCOUNT_RISK_GOVERNOR_MQH

#include "../Config/V20Config.mqh"

#define V20_GOV_SCHEMA 1
#define V20_GOV_MAX_RES 16
#define V20_GOV_MAX_POS 32

enum ENUM_V20_RESERVATION_STATE
  {
   V20_RES_NONE = 0,
   V20_RES_RESERVED,
   V20_RES_CONFIRMED,
   V20_RES_RELEASED,
   V20_RES_EXPIRED
  };

struct V20Reservation
  {
   long     id;
   string   symbol;
   double   risk_money;
   datetime created;
   datetime expires;
   ENUM_V20_RESERVATION_STATE state;
   long     chart_id;
   ulong    position_ticket;
  };

struct V20GovPosition
  {
   ulong  ticket;
   string symbol;
   double initial_risk;
   double volume;
  };

// Runtime (authoritative disk + memory under lock)
V20Reservation g_gov_res[V20_GOV_MAX_RES];
int            g_gov_res_count = 0;
V20GovPosition g_gov_pos[V20_GOV_MAX_POS];
int            g_gov_pos_count = 0;
long           g_gov_next_id = 1;
bool           g_gov_ready = false;
string         g_gov_path = "";

// Session identity — in-memory ledger is valid ONLY for this bound account
long     g_gov_session_login  = 0;
string   g_gov_session_server = "";
ulong    g_gov_session_magic  = 0;
bool     g_gov_session_bound  = false;

//+------------------------------------------------------------------+
string AccountRiskGovernor_SanitizeServer(const string server)
  {
   string s = server;
   StringReplace(s, " ", "_");
   StringReplace(s, "\\", "_");
   StringReplace(s, "/", "_");
   StringReplace(s, ":", "_");
   return s;
  }

//+------------------------------------------------------------------+
//| Filename from SESSION identity when bound (same-account multi-chart)|
//+------------------------------------------------------------------+
string AccountRiskGovernor_FileName()
  {
   long  login;
   string server;
   ulong magic;
   if(g_gov_session_bound)
     {
      login  = g_gov_session_login;
      server = g_gov_session_server;
      magic  = g_gov_session_magic;
     }
   else
     {
      login  = AccountInfoInteger(ACCOUNT_LOGIN);
      server = AccountInfoString(ACCOUNT_SERVER);
      magic  = InpMagicNumber;
     }
   string safe = AccountRiskGovernor_SanitizeServer(server);
   // magic as decimal string without narrowing to int for path
   return StringFormat("V20_GOV_%d_%s_%s.state",
                       (int)login, safe, IntegerToString((long)magic));
  }

string AccountRiskGovernor_LockName()
  {
   return AccountRiskGovernor_FileName() + ".lock";
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_SessionMatchesLive()
  {
   if(!g_gov_session_bound)
      return false;
   if(AccountInfoInteger(ACCOUNT_LOGIN) != g_gov_session_login)
      return false;
   if(AccountInfoString(ACCOUNT_SERVER) != g_gov_session_server)
      return false;
   if(InpMagicNumber != g_gov_session_magic)
      return false;
   return true;
  }

//+------------------------------------------------------------------+
void AccountRiskGovernor_ResetMemory()
  {
   g_gov_res_count = 0;
   g_gov_pos_count = 0;
   g_gov_next_id   = 1;
   g_gov_ready     = false;
   g_gov_path      = "";
   // zero first slots for cleanliness (arrays remain allocated)
   ZeroMemory(g_gov_res);
   ZeroMemory(g_gov_pos);
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_AcquireLock(const int max_retries = 25)
  {
   string lock_name = AccountRiskGovernor_LockName();
   for(int i = 0; i < max_retries; i++)
     {
      if(!FileIsExist(lock_name, FILE_COMMON))
        {
         int h = FileOpen(lock_name, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
         if(h != INVALID_HANDLE)
           {
            FileWriteString(h, IntegerToString((int)ChartID()) + "|" + IntegerToString((int)TimeCurrent()) + "\n");
            FileClose(h);
            return true;
           }
        }
      else
        {
         int h = FileOpen(lock_name, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
         if(h != INVALID_HANDLE)
           {
            string line = FileReadString(h);
            FileClose(h);
            int sep = StringFind(line, "|");
            int ts = 0;
            if(sep >= 0) ts = (int)StringToInteger(StringSubstr(line, sep + 1));
            if(ts > 0 && (TimeCurrent() - ts) > 12)
              {
               FileDelete(lock_name, FILE_COMMON);
               continue;
              }
           }
        }
      Sleep(40);
     }
   return false;
  }

void AccountRiskGovernor_ReleaseLock()
  {
   string lock_name = AccountRiskGovernor_LockName();
   if(FileIsExist(lock_name, FILE_COMMON))
      FileDelete(lock_name, FILE_COMMON);
  }

//+------------------------------------------------------------------+
double AccountRiskGovernor_PositionCountedRisk(const string symbol, const ulong ticket)
  {
   if(!PositionSelectByTicket(ticket)) return 0.0;
   if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagicNumber) return 0.0;
   if(PositionGetString(POSITION_SYMBOL) != symbol && symbol != "")
     {
      // allow empty symbol filter to mean any
     }

   double volume = PositionGetDouble(POSITION_VOLUME);
   double open_px = PositionGetDouble(POSITION_PRICE_OPEN);
   double sl = PositionGetDouble(POSITION_SL);
   long ptype = PositionGetInteger(POSITION_TYPE);
   if(volume <= 0 || sl <= 0) return 0.0;

   double cur_ref = (ptype == POSITION_TYPE_BUY) ? SymbolInfoDouble(PositionGetString(POSITION_SYMBOL), SYMBOL_BID)
                                                   : SymbolInfoDouble(PositionGetString(POSITION_SYMBOL), SYMBOL_ASK);
   if(cur_ref <= 0) cur_ref = open_px;

   double loss_initial = 0.0, loss_current = 0.0;
   ENUM_ORDER_TYPE ot = (ptype == POSITION_TYPE_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;

   // Initial geometry risk (entry → SL)
   if(OrderCalcProfit(ot, PositionGetString(POSITION_SYMBOL), volume, open_px, sl, loss_initial))
      loss_initial = MathAbs(loss_initial);
   // Current remaining risk (ref → SL); if SL is already past market, remaining ~0
   if(OrderCalcProfit(ot, PositionGetString(POSITION_SYMBOL), volume, cur_ref, sl, loss_current))
      loss_current = MathAbs(loss_current);

   // Also check stored initial from ledger if present
   double stored_initial = 0.0;
   for(int i = 0; i < g_gov_pos_count; i++)
     {
      if(g_gov_pos[i].ticket == ticket)
        {
         stored_initial = g_gov_pos[i].initial_risk;
         break;
        }
     }

   double counted = MathMax(loss_initial, loss_current);
   counted = MathMax(counted, stored_initial);
   return counted;
  }

//+------------------------------------------------------------------+
void AccountRiskGovernor_ReconcileBrokerUnlocked()
  {
   // Expire stale reservations
   datetime now = TimeCurrent();
   for(int i = g_gov_res_count - 1; i >= 0; i--)
     {
      if(g_gov_res[i].state == V20_RES_RESERVED && now > g_gov_res[i].expires)
        {
         // If a matching position appeared, confirm; else expire
         bool found = false;
         for(int p = PositionsTotal() - 1; p >= 0; p--)
           {
            ulong t = PositionGetTicket(p);
            if(t == 0) continue;
            if(!PositionSelectByTicket(t)) continue;
            if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagicNumber) continue;
            if(PositionGetString(POSITION_SYMBOL) != g_gov_res[i].symbol) continue;
            // heuristic: any V20 pos on symbol created near reservation
            datetime pt = (datetime)PositionGetInteger(POSITION_TIME);
            if(pt >= g_gov_res[i].created - 2)
              {
               g_gov_res[i].state = V20_RES_CONFIRMED;
               g_gov_res[i].position_ticket = t;
               found = true;
               // ensure pos ledger entry
               bool have = false;
               for(int k = 0; k < g_gov_pos_count; k++)
                  if(g_gov_pos[k].ticket == t) { have = true; break; }
               if(!have && g_gov_pos_count < V20_GOV_MAX_POS)
                 {
                  g_gov_pos[g_gov_pos_count].ticket = t;
                  g_gov_pos[g_gov_pos_count].symbol = g_gov_res[i].symbol;
                  g_gov_pos[g_gov_pos_count].initial_risk = g_gov_res[i].risk_money;
                  g_gov_pos[g_gov_pos_count].volume = PositionGetDouble(POSITION_VOLUME);
                  g_gov_pos_count++;
                 }
               break;
              }
           }
         if(!found)
           {
            g_gov_res[i].state = V20_RES_EXPIRED;
            Print("[V20][GOVERNOR] reservation expired | id=", g_gov_res[i].id,
                  " | symbol=", g_gov_res[i].symbol,
                  " | risk=", DoubleToString(g_gov_res[i].risk_money, 2));
           }
        }
     }

   // Compact dead reservations
   int w = 0;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state == V20_RES_RESERVED || g_gov_res[i].state == V20_RES_CONFIRMED)
        {
         if(w != i) g_gov_res[w] = g_gov_res[i];
         w++;
        }
     }
   g_gov_res_count = w;

   // Rebuild live position set from broker (all symbols, this magic)
   V20GovPosition fresh[V20_GOV_MAX_POS];
   int fc = 0;
   for(int p = PositionsTotal() - 1; p >= 0; p--)
     {
      ulong t = PositionGetTicket(p);
      if(t == 0) continue;
      if(!PositionSelectByTicket(t)) continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagicNumber) continue;
      if(fc >= V20_GOV_MAX_POS) break;
      string sym = PositionGetString(POSITION_SYMBOL);
      double stored = 0.0;
      for(int k = 0; k < g_gov_pos_count; k++)
         if(g_gov_pos[k].ticket == t) { stored = g_gov_pos[k].initial_risk; break; }
      // also from confirmed reservations
      for(int k = 0; k < g_gov_res_count; k++)
         if(g_gov_res[k].position_ticket == t && g_gov_res[k].risk_money > stored)
            stored = g_gov_res[k].risk_money;
      fresh[fc].ticket = t;
      fresh[fc].symbol = sym;
      fresh[fc].volume = PositionGetDouble(POSITION_VOLUME);
      fresh[fc].initial_risk = stored;
      fc++;
     }
   g_gov_pos_count = fc;
   for(int i = 0; i < fc; i++)
      g_gov_pos[i] = fresh[i];

   // Drop confirmed reservations whose positions are gone
   w = 0;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state == V20_RES_CONFIRMED)
        {
         bool live = false;
         for(int k = 0; k < g_gov_pos_count; k++)
            if(g_gov_pos[k].ticket == g_gov_res[i].position_ticket) { live = true; break; }
         if(!live) continue; // drop
        }
      if(w != i) g_gov_res[w] = g_gov_res[i];
      w++;
     }
   g_gov_res_count = w;
  }

//+------------------------------------------------------------------+
void AccountRiskGovernor_CalcExposure(double &agg_open, double &agg_res,
                                      const string symbol,
                                      double &sym_open, double &sym_res)
  {
   agg_open = 0; agg_res = 0; sym_open = 0; sym_res = 0;
   for(int i = 0; i < g_gov_pos_count; i++)
     {
      double r = AccountRiskGovernor_PositionCountedRisk(g_gov_pos[i].symbol, g_gov_pos[i].ticket);
      if(r <= 0 && g_gov_pos[i].initial_risk > 0)
         r = g_gov_pos[i].initial_risk;
      agg_open += r;
      if(g_gov_pos[i].symbol == symbol)
         sym_open += r;
     }
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state != V20_RES_RESERVED) continue;
      agg_res += g_gov_res[i].risk_money;
      if(g_gov_res[i].symbol == symbol)
         sym_res += g_gov_res[i].risk_money;
     }
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_SaveUnlocked()
  {
   // Mandatory: never write session A ledger under account B identity
   if(!AccountRiskGovernor_SessionMatchesLive())
     {
      Print("[V20][GOVERNOR][SAVE_SKIP] session identity differs from live account",
            " | session_login=", g_gov_session_login,
            " | session_server=", g_gov_session_server,
            " | session_magic=", (long)g_gov_session_magic,
            " | live_login=", AccountInfoInteger(ACCOUNT_LOGIN),
            " | live_server=", AccountInfoString(ACCOUNT_SERVER),
            " | live_magic=", (long)InpMagicNumber,
            " | bound=", (g_gov_session_bound ? "Y" : "N"));
      return false;
     }

   string path = AccountRiskGovernor_FileName(); // session-based when bound
   string tmp = path + ".tmp";
   int h = FileOpen(tmp, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE) return false;

   FileWriteString(h, "schema=" + IntegerToString(V20_GOV_SCHEMA) + "\n");
   FileWriteString(h, "login=" + IntegerToString((int)g_gov_session_login) + "\n");
   FileWriteString(h, "server=" + g_gov_session_server + "\n");
   FileWriteString(h, "magic=" + IntegerToString((long)g_gov_session_magic) + "\n");
   FileWriteString(h, "next_id=" + IntegerToString((int)g_gov_next_id) + "\n");
   FileWriteString(h, "updated=" + IntegerToString((int)TimeCurrent()) + "\n");

   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state != V20_RES_RESERVED && g_gov_res[i].state != V20_RES_CONFIRMED)
         continue;
      FileWriteString(h, StringFormat("RES|%d|%s|%.2f|%d|%d|%d|%d|%d\n",
         (int)g_gov_res[i].id,
         g_gov_res[i].symbol,
         g_gov_res[i].risk_money,
         (int)g_gov_res[i].created,
         (int)g_gov_res[i].expires,
         (int)g_gov_res[i].state,
         (int)g_gov_res[i].chart_id,
         (int)g_gov_res[i].position_ticket));
     }
   for(int i = 0; i < g_gov_pos_count; i++)
     {
      FileWriteString(h, StringFormat("POS|%d|%s|%.2f|%.4f\n",
         (int)g_gov_pos[i].ticket,
         g_gov_pos[i].symbol,
         g_gov_pos[i].initial_risk,
         g_gov_pos[i].volume));
     }
   FileClose(h);

   if(FileIsExist(path, FILE_COMMON))
      FileDelete(path, FILE_COMMON);
   int src = FileOpen(tmp, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   int dst = FileOpen(path, FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(src == INVALID_HANDLE || dst == INVALID_HANDLE)
     {
      if(src != INVALID_HANDLE) FileClose(src);
      if(dst != INVALID_HANDLE) FileClose(dst);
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
   return true;
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_LoadUnlocked()
  {
   g_gov_res_count = 0;
   g_gov_pos_count = 0;
   g_gov_path = AccountRiskGovernor_FileName();
   if(!FileIsExist(g_gov_path, FILE_COMMON))
     {
      g_gov_next_id = 1;
      return true; // empty ledger ok — brand-new account
     }
   int h = FileOpen(g_gov_path, FILE_READ|FILE_TXT|FILE_ANSI|FILE_COMMON);
   if(h == INVALID_HANDLE) return false;

   long file_login = -1;
   string file_server = "";
   long file_magic = -1;
   int schema = -1;

   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      if(StringLen(line) == 0) continue;
      if(StringFind(line, "schema=") == 0)
         schema = (int)StringToInteger(StringSubstr(line, 7));
      else if(StringFind(line, "login=") == 0)
         file_login = (long)StringToInteger(StringSubstr(line, 6));
      else if(StringFind(line, "server=") == 0)
         file_server = StringSubstr(line, 7);
      else if(StringFind(line, "magic=") == 0)
         file_magic = StringToInteger(StringSubstr(line, 6));
      else if(StringFind(line, "next_id=") == 0)
         g_gov_next_id = (long)StringToInteger(StringSubstr(line, 8));
      else if(StringFind(line, "RES|") == 0)
        {
         string parts[];
         int n = StringSplit(line, '|', parts);
         if(n >= 8 && g_gov_res_count < V20_GOV_MAX_RES)
           {
            g_gov_res[g_gov_res_count].id = (long)StringToInteger(parts[1]);
            g_gov_res[g_gov_res_count].symbol = parts[2];
            g_gov_res[g_gov_res_count].risk_money = StringToDouble(parts[3]);
            g_gov_res[g_gov_res_count].created = (datetime)StringToInteger(parts[4]);
            g_gov_res[g_gov_res_count].expires = (datetime)StringToInteger(parts[5]);
            g_gov_res[g_gov_res_count].state = (ENUM_V20_RESERVATION_STATE)StringToInteger(parts[6]);
            g_gov_res[g_gov_res_count].chart_id = (long)StringToInteger(parts[7]);
            g_gov_res[g_gov_res_count].position_ticket = (n >= 9) ? (ulong)StringToInteger(parts[8]) : 0;
            g_gov_res_count++;
           }
        }
      else if(StringFind(line, "POS|") == 0)
        {
         string parts[];
         int n = StringSplit(line, '|', parts);
         if(n >= 5 && g_gov_pos_count < V20_GOV_MAX_POS)
           {
            g_gov_pos[g_gov_pos_count].ticket = (ulong)StringToInteger(parts[1]);
            g_gov_pos[g_gov_pos_count].symbol = parts[2];
            g_gov_pos[g_gov_pos_count].initial_risk = StringToDouble(parts[3]);
            g_gov_pos[g_gov_pos_count].volume = StringToDouble(parts[4]);
            g_gov_pos_count++;
           }
        }
     }
   FileClose(h);

   if(schema != V20_GOV_SCHEMA && schema != -1)
     {
      Print("[V20][GOVERNOR] schema unsupported | ", schema);
      g_gov_res_count = 0;
      g_gov_pos_count = 0;
      return false;
     }
   // Identity must match SESSION (bound at Init), not a post-switch live identity alone
   long   expect_login  = g_gov_session_bound ? g_gov_session_login  : AccountInfoInteger(ACCOUNT_LOGIN);
   string expect_server = g_gov_session_bound ? g_gov_session_server : AccountInfoString(ACCOUNT_SERVER);
   ulong  expect_magic  = g_gov_session_bound ? g_gov_session_magic  : InpMagicNumber;
   if(file_login > 0 && file_login != expect_login)
     {
      Print("[V20][GOVERNOR] identity mismatch login | file=", file_login, " | expect=", expect_login);
      g_gov_res_count = 0;
      g_gov_pos_count = 0;
      return false;
     }
   if(StringLen(file_server) > 0 && file_server != expect_server)
     {
      Print("[V20][GOVERNOR] identity mismatch server | file=", file_server, " | expect=", expect_server);
      g_gov_res_count = 0;
      g_gov_pos_count = 0;
      return false;
     }
   if(file_magic > 0 && (ulong)file_magic != expect_magic)
     {
      Print("[V20][GOVERNOR] identity mismatch magic | file=", file_magic, " | expect=", (long)expect_magic);
      g_gov_res_count = 0;
      g_gov_pos_count = 0;
      return false;
     }
   return true;
  }

//+------------------------------------------------------------------+
void AccountRiskGovernor_Init()
  {
   // Bind session identity first, then clear any prior-account runtime ledger
   g_gov_session_login  = AccountInfoInteger(ACCOUNT_LOGIN);
   g_gov_session_server = AccountInfoString(ACCOUNT_SERVER);
   g_gov_session_magic  = InpMagicNumber;
   g_gov_session_bound  = true;
   AccountRiskGovernor_ResetMemory();
   g_gov_path = AccountRiskGovernor_FileName();

   Print("[V20][GOVERNOR][BIND]",
         " | login=", g_gov_session_login,
         " | server=", g_gov_session_server,
         " | magic=", (long)g_gov_session_magic,
         " | path=", g_gov_path);

   if(!AccountRiskGovernor_AcquireLock())
     {
      Print("[V20][GOVERNOR] INIT lock failed — NEW ENTRIES FAIL-CLOSED until recoverable");
      return;
     }
   bool ok = AccountRiskGovernor_LoadUnlocked();
   if(ok)
     {
      AccountRiskGovernor_ReconcileBrokerUnlocked();
      // Save only if live still matches session (normally true on Init)
      AccountRiskGovernor_SaveUnlocked();
      g_gov_ready = true;
      Print("[V20][GOVERNOR] INIT ok | path=", AccountRiskGovernor_FileName(),
            " | positions=", g_gov_pos_count,
            " | reservations=", g_gov_res_count,
            " | agg_cap%=", DoubleToString(InpAggregateRiskPercent, 2),
            " | sym_cap%=", DoubleToString(InpSameSymbolRiskPercent, 2));
     }
   else
     {
      // Fail-closed for corrupt/mismatch — do not keep rejected file contents in memory
      AccountRiskGovernor_ResetMemory();
      g_gov_session_bound = true; // keep bind; ready stays false
      g_gov_path = AccountRiskGovernor_FileName();
      Print("[V20][GOVERNOR] INIT load failed — NEW ENTRIES FAIL-CLOSED");
     }
   AccountRiskGovernor_ReleaseLock();
  }

void AccountRiskGovernor_Deinit()
  {
   if(!g_gov_session_bound)
     {
      AccountRiskGovernor_ResetMemory();
      return;
     }
   if(!AccountRiskGovernor_SessionMatchesLive())
     {
      Print("[V20][GOVERNOR][DEINIT_SKIP_SAVE] session identity differs from live account",
            " | session_login=", g_gov_session_login,
            " | live_login=", AccountInfoInteger(ACCOUNT_LOGIN));
      AccountRiskGovernor_ResetMemory();
      g_gov_session_bound = false;
      return;
     }
   if(!g_gov_ready)
     {
      AccountRiskGovernor_ResetMemory();
      g_gov_session_bound = false;
      return;
     }
   if(!AccountRiskGovernor_AcquireLock())
     {
      AccountRiskGovernor_ResetMemory();
      g_gov_session_bound = false;
      return;
     }
   AccountRiskGovernor_ReconcileBrokerUnlocked();
   AccountRiskGovernor_SaveUnlocked();
   AccountRiskGovernor_ReleaseLock();
   AccountRiskGovernor_ResetMemory();
   g_gov_session_bound = false;
  }

//+------------------------------------------------------------------+
//| Reserve monetary risk for symbol. Returns reservation id or 0.     |
//+------------------------------------------------------------------+
long AccountRiskGovernor_Reserve(const string symbol, const double risk_money)
  {
   if(risk_money <= 0)
     {
      Print("[V20][GOVERNOR] REJECT | reason=INVALID_RISK | risk=", DoubleToString(risk_money, 2));
      return 0;
     }
   if(!g_gov_ready)
     {
      // try recover
      AccountRiskGovernor_Init();
      if(!g_gov_ready)
        {
         Print("[V20][GOVERNOR] REJECT | reason=GOVERNOR_UNAVAILABLE | FAIL-CLOSED");
         return 0;
        }
     }

   if(!AccountRiskGovernor_AcquireLock())
     {
      Print("[V20][GOVERNOR] REJECT | reason=LOCK_FAIL | FAIL-CLOSED");
      return 0;
     }

   if(!AccountRiskGovernor_LoadUnlocked())
     {
      Print("[V20][GOVERNOR] REJECT | reason=LOAD_FAIL | FAIL-CLOSED");
      AccountRiskGovernor_ReleaseLock();
      return 0;
     }
   AccountRiskGovernor_ReconcileBrokerUnlocked();

   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0)
     {
      Print("[V20][GOVERNOR] REJECT | reason=INVALID_EQUITY");
      AccountRiskGovernor_ReleaseLock();
      return 0;
     }

   double agg_cap = equity * (InpAggregateRiskPercent / 100.0);
   double sym_cap = equity * (InpSameSymbolRiskPercent / 100.0);

   double agg_open = 0, agg_res = 0, sym_open = 0, sym_res = 0;
   AccountRiskGovernor_CalcExposure(agg_open, agg_res, symbol, sym_open, sym_res);

   if(agg_open + agg_res + risk_money > agg_cap + 1e-6)
     {
      Print("[V20][GOVERNOR] REJECT | reason=AGGREGATE_CAP",
            " | symbol=", symbol,
            " | requested=", DoubleToString(risk_money, 2),
            " | aggregate_open=", DoubleToString(agg_open, 2),
            " | aggregate_reserved=", DoubleToString(agg_res, 2),
            " | aggregate_cap=", DoubleToString(agg_cap, 2),
            " | equity=", DoubleToString(equity, 2));
      AccountRiskGovernor_SaveUnlocked();
      AccountRiskGovernor_ReleaseLock();
      return 0;
     }

   if(sym_open + sym_res + risk_money > sym_cap + 1e-6)
     {
      Print("[V20][GOVERNOR] REJECT | reason=SAME_SYMBOL_CAP",
            " | symbol=", symbol,
            " | requested=", DoubleToString(risk_money, 2),
            " | symbol_open=", DoubleToString(sym_open, 2),
            " | symbol_reserved=", DoubleToString(sym_res, 2),
            " | symbol_cap=", DoubleToString(sym_cap, 2),
            " | equity=", DoubleToString(equity, 2));
      AccountRiskGovernor_SaveUnlocked();
      AccountRiskGovernor_ReleaseLock();
      return 0;
     }

   if(g_gov_res_count >= V20_GOV_MAX_RES)
     {
      Print("[V20][GOVERNOR] REJECT | reason=RESERVATION_TABLE_FULL");
      AccountRiskGovernor_ReleaseLock();
      return 0;
     }

   long id = g_gov_next_id++;
   int idx = g_gov_res_count++;
   g_gov_res[idx].id = id;
   g_gov_res[idx].symbol = symbol;
   g_gov_res[idx].risk_money = risk_money;
   g_gov_res[idx].created = TimeCurrent();
   g_gov_res[idx].expires = TimeCurrent() + MathMax(5, InpReservationTTLSeconds);
   g_gov_res[idx].state = V20_RES_RESERVED;
   g_gov_res[idx].chart_id = ChartID();
   g_gov_res[idx].position_ticket = 0;

   AccountRiskGovernor_SaveUnlocked();
   AccountRiskGovernor_ReleaseLock();

   Print("[V20][GOVERNOR] RESERVE OK",
         " | reservation=", id,
         " | symbol=", symbol,
         " | requested=", DoubleToString(risk_money, 2),
         " | aggregate_open=", DoubleToString(agg_open, 2),
         " | aggregate_reserved=", DoubleToString(agg_res, 2),
         " | aggregate_cap=", DoubleToString(agg_cap, 2),
         " | symbol_open=", DoubleToString(sym_open, 2),
         " | symbol_reserved=", DoubleToString(sym_res, 2),
         " | symbol_cap=", DoubleToString(sym_cap, 2),
         " | equity=", DoubleToString(equity, 2));
   return id;
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_Confirm(const long reservation_id, const ulong position_ticket)
  {
   if(reservation_id <= 0) return false;
   if(!AccountRiskGovernor_AcquireLock())
     {
      Print("[V20][GOVERNOR] CONFIRM lock fail | id=", reservation_id);
      return false;
     }
   AccountRiskGovernor_LoadUnlocked();
   AccountRiskGovernor_ReconcileBrokerUnlocked();

   bool ok = false;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].id != reservation_id) continue;
      g_gov_res[i].state = V20_RES_CONFIRMED;
      g_gov_res[i].position_ticket = position_ticket;
      // ledger position
      bool have = false;
      for(int k = 0; k < g_gov_pos_count; k++)
         if(g_gov_pos[k].ticket == position_ticket) { have = true; g_gov_pos[k].initial_risk = g_gov_res[i].risk_money; break; }
      if(!have && g_gov_pos_count < V20_GOV_MAX_POS)
        {
         g_gov_pos[g_gov_pos_count].ticket = position_ticket;
         g_gov_pos[g_gov_pos_count].symbol = g_gov_res[i].symbol;
         g_gov_pos[g_gov_pos_count].initial_risk = g_gov_res[i].risk_money;
         g_gov_pos[g_gov_pos_count].volume = 0;
         if(PositionSelectByTicket(position_ticket))
            g_gov_pos[g_gov_pos_count].volume = PositionGetDouble(POSITION_VOLUME);
         g_gov_pos_count++;
        }
      ok = true;
      Print("[V20][GOVERNOR] CONFIRM | reservation=", reservation_id, " | ticket=", position_ticket,
            " | risk=", DoubleToString(g_gov_res[i].risk_money, 2));
      break;
     }
   AccountRiskGovernor_SaveUnlocked();
   AccountRiskGovernor_ReleaseLock();
   return ok;
  }

//+------------------------------------------------------------------+
bool AccountRiskGovernor_Release(const long reservation_id)
  {
   if(reservation_id <= 0) return false;
   if(!AccountRiskGovernor_AcquireLock())
     {
      Print("[V20][GOVERNOR] RELEASE lock fail | id=", reservation_id);
      return false;
     }
   AccountRiskGovernor_LoadUnlocked();
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].id != reservation_id) continue;
      g_gov_res[i].state = V20_RES_RELEASED;
      Print("[V20][GOVERNOR] RELEASE | reservation=", reservation_id,
            " | symbol=", g_gov_res[i].symbol,
            " | risk=", DoubleToString(g_gov_res[i].risk_money, 2));
      break;
     }
   // compact
   int w = 0;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state == V20_RES_RESERVED || g_gov_res[i].state == V20_RES_CONFIRMED)
        {
         if(w != i) g_gov_res[w] = g_gov_res[i];
         w++;
        }
     }
   g_gov_res_count = w;
   AccountRiskGovernor_SaveUnlocked();
   AccountRiskGovernor_ReleaseLock();
   return true;
  }

//+------------------------------------------------------------------+
void AccountRiskGovernor_OnPositionClosed(const ulong ticket)
  {
   if(!AccountRiskGovernor_AcquireLock()) return;
   AccountRiskGovernor_LoadUnlocked();
   int w = 0;
   for(int i = 0; i < g_gov_pos_count; i++)
     {
      if(g_gov_pos[i].ticket == ticket) continue;
      if(w != i) g_gov_pos[w] = g_gov_pos[i];
      w++;
     }
   g_gov_pos_count = w;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].position_ticket == ticket)
         g_gov_res[i].state = V20_RES_RELEASED;
     }
   w = 0;
   for(int i = 0; i < g_gov_res_count; i++)
     {
      if(g_gov_res[i].state == V20_RES_RESERVED || g_gov_res[i].state == V20_RES_CONFIRMED)
        {
         if(w != i) g_gov_res[w] = g_gov_res[i];
         w++;
        }
     }
   g_gov_res_count = w;
   AccountRiskGovernor_SaveUnlocked();
   AccountRiskGovernor_ReleaseLock();
   Print("[V20][GOVERNOR] position closed | ticket=", ticket, " | capacity released");
  }

#endif // V20_ACCOUNT_RISK_GOVERNOR_MQH
