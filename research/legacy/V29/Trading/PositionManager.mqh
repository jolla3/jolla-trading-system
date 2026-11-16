//+------------------------------------------------------------------+
//| PositionManager.mqh                                                 |
//| Owns: existing position discovery, position state, restart         |
//| recovery, durable persistence. Rulebook Sec 34, 84-85, 113.         |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #11, #12, #13, #43, #44,     |
//| #48, #49.                                                            |
//+------------------------------------------------------------------+
#ifndef V20_POSITION_MANAGER_MQH
#define V20_POSITION_MANAGER_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"

#include "../Core/V20Types.mqh"
#include "../Market/MarketData.mqh"
#include "../Diagnostics/TradeJournal.mqh"

PositionState g_position;
bool          g_invariant_violation = false; // Audit #48: >1 matching position detected

void PositionManager_Init()
  {
   ZeroMemory(g_position);
   g_position.is_open = false;
   g_invariant_violation = false;
  }

//+------------------------------------------------------------------+
//| Finds ALL broker positions owned by this EA on this symbol.        |
//| Audit #48: the one-position invariant must be actively verified,   |
//| not just assumed.                                                    |
//+------------------------------------------------------------------+
int PositionManager_FindAllBrokerTickets(ulong &tickets[])
  {
   ArrayResize(tickets, 0);
   int count = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagicNumber) continue;
      if(PositionGetString(POSITION_SYMBOL) != g_symbol) continue;
      ArrayResize(tickets, count + 1);
      tickets[count] = ticket;
      count++;
     }
   return count;
  }

ulong PositionManager_FindBrokerTicket()
  {
   ulong tickets[];
   int n = PositionManager_FindAllBrokerTickets(tickets);
   if(n == 0) return 0;
   return tickets[0];
  }

//+------------------------------------------------------------------+
//| Must be called every tick (Audit #48). Sets g_invariant_violation   |
//| and blocks new entries via that flag if more than one matching      |
//| position is ever found - this should be structurally impossible     |
//| but is verified rather than assumed.                                 |
//+------------------------------------------------------------------+
void PositionManager_CheckInvariant()
  {
   ulong tickets[];
   int n = PositionManager_FindAllBrokerTickets(tickets);
   if(n > 1)
     {
      if(!g_invariant_violation)
         Print("[V20][ERROR] CRITICAL INVARIANT VIOLATION | ", n, " V20 positions found on ", g_symbol,
               " (expected <= 1). NEW ENTRIES BLOCKED. Manual reconciliation required.");
      g_invariant_violation = true;
     }
   else
     {
      g_invariant_violation = false;
     }
  }

bool PositionManager_HasPosition()
  {
   return g_position.is_open;
  }

//+------------------------------------------------------------------+
//| Retries locating the position actually created by a just-submitted |
//| order (Audit #10: never trust res.order as a position ticket).     |
//| Polls broker state briefly since position registration can lag the |
//| OrderSend() return by a moment.                                    |
//+------------------------------------------------------------------+
ulong PositionManager_WaitForNewPosition(const int max_attempts = 5, const int delay_ms = 200)
  {
   for(int attempt = 1; attempt <= max_attempts; attempt++)
     {
      ulong tickets[];
      int n = PositionManager_FindAllBrokerTickets(tickets);
      if(n == 1)
         return tickets[0];
      if(n > 1)
        {
         Print("[V20][ERROR] PositionManager_WaitForNewPosition | multiple positions found while waiting for one new entry");
         return 0;
        }
      if(attempt < max_attempts)
         Sleep(delay_ms);
     }
   Print("[V20][ERROR] PositionManager_WaitForNewPosition | broker accepted order but no position appeared after ", max_attempts, " attempts");
   return 0;
  }

//+------------------------------------------------------------------+
//| Durable state persistence (Audit #11/#12/#57/#58). One small text  |
//| file per symbol, rewritten on every meaningful state change.       |
//+------------------------------------------------------------------+
string PositionManager_StateFileName()
  {
   return "V20_State_" + g_symbol + ".txt";
  }

void PositionManager_SaveState()
  {
   if(!g_position.is_open)
     {
      // Nothing open - remove any stale state file so a future restart
      // doesn't try to recover a trade that no longer exists.
      if(FileIsExist(PositionManager_StateFileName()))
         FileDelete(PositionManager_StateFileName());
      return;
     }

   int h = FileOpen(PositionManager_StateFileName(), FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(h == INVALID_HANDLE)
     {
      Print("[V20][ERROR] PositionManager_SaveState | could not open state file for write");
      return;
     }

   FileWriteString(h, "ticket=" + IntegerToString((long)g_position.ticket) + "\n");
   FileWriteString(h, "direction=" + IntegerToString(g_position.direction) + "\n");
   FileWriteString(h, "entry_price=" + DoubleToString(g_position.entry_price, 10) + "\n");
   FileWriteString(h, "initial_sl=" + DoubleToString(g_position.initial_sl, 10) + "\n");
   FileWriteString(h, "initial_risk_distance=" + DoubleToString(g_position.initial_risk_distance, 10) + "\n");
   FileWriteString(h, "initial_risk_money=" + DoubleToString(g_position.initial_risk_money, 10) + "\n");
   FileWriteString(h, "open_time=" + IntegerToString((long)g_position.open_time) + "\n");
   FileWriteString(h, "protected_anchor_price=" + DoubleToString(g_position.protected_anchor_price, 10) + "\n");
   FileWriteString(h, "has_anchor=" + IntegerToString(g_position.has_anchor ? 1 : 0) + "\n");
   FileWriteString(h, "protected_anchor_swing_id=" + IntegerToString((long)g_position.protected_anchor_swing_id) + "\n");
   FileWriteString(h, "breakeven_done=" + IntegerToString(g_position.breakeven_done ? 1 : 0) + "\n");
   FileWriteString(h, "entry_signal_id=" + IntegerToString((long)g_position.entry_signal_id) + "\n");
   FileWriteString(h, "entry_setup_type=" + IntegerToString((int)g_position.entry_setup_type) + "\n");
   FileWriteString(h, "entry_reference_swing_id=" + IntegerToString((long)g_position.entry_reference_swing_id) + "\n");
   FileWriteString(h, "entry_reference_price=" + DoubleToString(g_position.entry_reference_price, 10) + "\n");
   FileWriteString(h, "entry_bos_id=" + IntegerToString((long)g_position.entry_bos_id) + "\n");
   FileWriteString(h, "entry_sweep_id=" + IntegerToString((long)g_position.entry_sweep_id) + "\n");
   FileWriteString(h, "entry_atr=" + DoubleToString(g_position.entry_atr, 10) + "\n");
   FileWriteString(h, "entry_market_state=" + IntegerToString((int)g_position.entry_market_state) + "\n");
   // V20(25): management state survival across restart
   FileWriteString(h, "anchor_source=" + g_position.anchor_source + "\n");
   FileWriteString(h, "post_entry_confirmed=" + IntegerToString(g_position.post_entry_confirmed ? 1 : 0) + "\n");
   FileWriteString(h, "post_entry_swing_id=" + IntegerToString((long)g_position.post_entry_swing_id) + "\n");
   FileWriteString(h, "expected_next_leg=" + g_position.expected_next_leg + "\n");
   FileWriteString(h, "target_1=" + DoubleToString(g_position.target_1, 10) + "\n");
   FileWriteString(h, "target_2=" + DoubleToString(g_position.target_2, 10) + "\n");
   FileClose(h);
  }

//+------------------------------------------------------------------+
//| Attempts to load a previously-saved state file matching the given  |
//| broker ticket. Returns true only if the file exists AND its saved  |
//| ticket matches (i.e. it genuinely describes the currently open      |
//| broker position, not a stale leftover from a previous trade).       |
//+------------------------------------------------------------------+
bool PositionManager_LoadStateForTicket(const ulong ticket)
  {
   string fname = PositionManager_StateFileName();
   if(!FileIsExist(fname)) return false;

   int h = FileOpen(fname, FILE_READ|FILE_TXT|FILE_ANSI);
   if(h == INVALID_HANDLE) return false;

   ulong file_ticket = 0;
   double entry_price=0, initial_sl=0, initial_risk_distance=0, initial_risk_money=0;
   double protected_anchor_price=0, entry_reference_price=0, entry_atr=0;
   long open_time=0, protected_anchor_swing_id=0, entry_signal_id=0;
   long entry_reference_swing_id=0, entry_bos_id=0, entry_sweep_id=0;
   int direction=0, entry_setup_type=0, entry_market_state=0;
   bool has_anchor=false, breakeven_done=false;
   bool post_entry_confirmed=false;
   string anchor_source="";
   string expected_next_leg="";
   long post_entry_swing_id=0;
   double target_1=0, target_2=0;

   while(!FileIsEnding(h))
     {
      string line = FileReadString(h);
      int eq = StringFind(line, "=");
      if(eq < 0) continue;
      string key = StringSubstr(line, 0, eq);
      string val = StringSubstr(line, eq + 1);

      if(key == "ticket") file_ticket = (ulong)StringToInteger(val);
      else if(key == "direction") direction = (int)StringToInteger(val);
      else if(key == "entry_price") entry_price = StringToDouble(val);
      else if(key == "initial_sl") initial_sl = StringToDouble(val);
      else if(key == "initial_risk_distance") initial_risk_distance = StringToDouble(val);
      else if(key == "initial_risk_money") initial_risk_money = StringToDouble(val);
      else if(key == "open_time") open_time = StringToInteger(val);
      else if(key == "protected_anchor_price") protected_anchor_price = StringToDouble(val);
      else if(key == "has_anchor") has_anchor = (StringToInteger(val) != 0);
      else if(key == "protected_anchor_swing_id") protected_anchor_swing_id = StringToInteger(val);
      else if(key == "anchor_source") anchor_source = val;
      else if(key == "post_entry_confirmed") post_entry_confirmed = (StringToInteger(val) != 0);
      else if(key == "post_entry_swing_id") post_entry_swing_id = StringToInteger(val);
      else if(key == "expected_next_leg") expected_next_leg = val;
      else if(key == "target_1") target_1 = StringToDouble(val);
      else if(key == "target_2") target_2 = StringToDouble(val);
      else if(key == "breakeven_done") breakeven_done = (StringToInteger(val) != 0);
      else if(key == "entry_signal_id") entry_signal_id = StringToInteger(val);
      else if(key == "entry_setup_type") entry_setup_type = (int)StringToInteger(val);
      else if(key == "entry_reference_swing_id") entry_reference_swing_id = StringToInteger(val);
      else if(key == "entry_reference_price") entry_reference_price = StringToDouble(val);
      else if(key == "entry_bos_id") entry_bos_id = StringToInteger(val);
      else if(key == "entry_sweep_id") entry_sweep_id = StringToInteger(val);
      else if(key == "entry_atr") entry_atr = StringToDouble(val);
      else if(key == "entry_market_state") entry_market_state = (int)StringToInteger(val);
     }
   FileClose(h);

   if(file_ticket != ticket)
     {
      Print("[V20][POSITION] Saved state file ticket (", file_ticket, ") does not match broker ticket (",
            ticket, ") - discarding, will reconstruct from broker only");
      return false;
     }

   g_position.ticket                    = ticket;
   g_position.direction                 = direction;
   g_position.entry_price               = entry_price;
   g_position.initial_sl                = initial_sl;
   g_position.initial_risk_distance     = initial_risk_distance;
   g_position.initial_risk_money        = initial_risk_money;
   g_position.open_time                 = (datetime)open_time;
   g_position.protected_anchor_price    = protected_anchor_price;
   g_position.has_anchor                = has_anchor;
   g_position.protected_anchor_swing_id = protected_anchor_swing_id;
   g_position.breakeven_done            = breakeven_done;
   g_position.entry_signal_id           = entry_signal_id;
   g_position.entry_setup_type          = (ENUM_ENTRY_TYPE)entry_setup_type;
   g_position.entry_reference_swing_id  = entry_reference_swing_id;
   g_position.entry_reference_price     = entry_reference_price;
   g_position.entry_bos_id              = entry_bos_id;
   g_position.entry_sweep_id            = entry_sweep_id;
   g_position.entry_atr                 = entry_atr;
   g_position.entry_market_state        = (ENUM_MARKET_STATE)entry_market_state;
   g_position.anchor_source             = anchor_source;
   g_position.post_entry_confirmed      = post_entry_confirmed;
   g_position.post_entry_swing_id       = post_entry_swing_id;
   g_position.expected_next_leg         = expected_next_leg;
   g_position.target_1                  = target_1;
   g_position.target_2                  = target_2;
   // Never invent post-entry confirmation on incomplete recovery
   if(anchor_source == "" && !post_entry_confirmed)
      g_position.anchor_source = "UNAVAILABLE";
   g_position.metadata_reconstructed    = false; // genuinely recovered, not fabricated

   return true;
  }

//+------------------------------------------------------------------+
//| Called from OnInit(). Reconstructs position state from durable      |
//| state first (Audit #11/#12); falls back to broker-only              |
//| reconstruction (explicitly marked reconstructed) only if no          |
//| matching saved state exists.                                        |
//+------------------------------------------------------------------+
void PositionManager_RecoverFromBroker()
  {
   ulong tickets[];
   int n = PositionManager_FindAllBrokerTickets(tickets);

   if(n == 0)
     {
      Print("[V20][POSITION] No existing V20 position found on restart");
      if(FileIsExist(PositionManager_StateFileName()))
         FileDelete(PositionManager_StateFileName()); // stale file, no matching position
      return;
     }
   if(n > 1)
     {
      Print("[V20][ERROR] CRITICAL | ", n, " V20 positions found on restart for ", g_symbol,
            " - refusing to auto-recover. NEW ENTRIES BLOCKED until manually reconciled.");
      g_invariant_violation = true;
      return;
     }

   ulong ticket = tickets[0];
   if(!PositionSelectByTicket(ticket))
     {
      Print("[V20][ERROR] PositionManager_RecoverFromBroker | could not select ticket ", ticket);
      return;
     }

   ZeroMemory(g_position);
   g_position.is_open  = true;
   g_position.symbol   = g_symbol;

   bool loaded = PositionManager_LoadStateForTicket(ticket);

   ENUM_POSITION_TYPE ptype = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
   double broker_entry = PositionGetDouble(POSITION_PRICE_OPEN);
   double broker_sl     = PositionGetDouble(POSITION_SL);
   int    broker_dir    = (ptype == POSITION_TYPE_BUY) ? SIGNAL_BUY : SIGNAL_SELL;

   if(!loaded)
     {
      // Audit #13/#17: do not fabricate ENTRY_BOS / MARKET_NEUTRAL as if
      // they were real. Best-available reconstruction from broker only,
      // explicitly flagged as such everywhere it is used/journaled.
      g_position.ticket                = ticket;
      g_position.direction             = broker_dir;
      g_position.entry_price           = broker_entry;
      g_position.current_sl            = broker_sl;
      g_position.initial_sl            = broker_sl; // best available - true initial SL is unrecoverable
      g_position.initial_risk_distance = MathAbs(g_position.entry_price - g_position.initial_sl);
      g_position.initial_risk_money    = 0.0; // unrecoverable without the saved state file
      g_position.open_time             = (datetime)PositionGetInteger(POSITION_TIME);
      g_position.has_anchor            = false;
      g_position.anchor_source         = "UNAVAILABLE";
      g_position.post_entry_confirmed  = false; // never invent post-entry structure
      g_position.post_entry_swing_id   = 0;
      g_position.expected_next_leg     = "UNAVAILABLE";
      g_position.target_1              = 0;
      g_position.target_2              = 0;
      g_position.breakeven_done        = (broker_dir == SIGNAL_BUY) ? (broker_sl >= broker_entry) : (broker_sl <= broker_entry);
      g_position.entry_signal_id       = 0;
      g_position.entry_setup_type      = ENTRY_BOS; // placeholder - see metadata_reconstructed
      g_position.entry_market_state    = MARKET_NEUTRAL; // placeholder - see metadata_reconstructed
      g_position.metadata_reconstructed= true;

      Print("[V20][POSITION] RESTART RECOVERY (BROKER-ONLY, no saved state found) | ticket=", ticket,
            " | dir=", (broker_dir==SIGNAL_BUY?"BUY":"SELL"), " | entry=", DoubleToString(broker_entry, g_digits),
            " | SL=", DoubleToString(broker_sl, g_digits),
            " | *** entry metadata is a PLACEHOLDER, not real - see metadata_reconstructed flag ***");
     }
   else
     {
      g_position.current_sl = broker_sl; // always trust broker for the live SL
      Print("[V20][POSITION] RESTART RECOVERY (from durable state) | ticket=", ticket,
            " | dir=", (g_position.direction==SIGNAL_BUY?"BUY":"SELL"),
            " | entry=", DoubleToString(g_position.entry_price, g_digits),
            " | SL=", DoubleToString(g_position.current_sl, g_digits),
            " | anchor=", (g_position.has_anchor ? DoubleToString(g_position.protected_anchor_price, g_digits) : "NONE"));
     }

   TradeJournal_OpenRecord(g_position.entry_signal_id, g_position.entry_setup_type, g_position.direction,
                            g_position.entry_price, PositionGetDouble(POSITION_VOLUME),
                            g_position.initial_sl, g_position.initial_risk_distance,
                            g_position.entry_market_state);
   if(g_position.metadata_reconstructed)
      g_current_trade.metadata_reconstructed = true;
  }

//+------------------------------------------------------------------+
//| Refresh local position state from the broker (call every tick).   |
//| Detects external close AND external modification (Audit #45/#49). |
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
//| Reconcile local SL with actual broker SL every management cycle.   |
//| If broker is more protective → adopt. If worse → log and keep      |
//| local intent (trailing will attempt to restore).                   |
//+------------------------------------------------------------------+
void PositionManager_ReconcileBrokerSL()
  {
   if(!g_position.is_open || g_position.ticket == 0) return;
   if(!PositionSelectByTicket(g_position.ticket)) return;

   double broker_sl = PositionGetDouble(POSITION_SL);
   double broker_tp = PositionGetDouble(POSITION_TP);
   double broker_vol = PositionGetDouble(POSITION_VOLUME);
   double local_sl  = g_position.current_sl;

   // Volume drift (e.g. partial close)
   // (volume not stored in all PositionState builds — best-effort log)
   if(broker_sl <= 0)
     {
      // No SL on broker — local may still have one; trailing will try to set
      return;
     }

   if(MathAbs(broker_sl - local_sl) < g_point * 0.5)
      return; // in sync

   bool broker_better = false;
   if(g_position.direction == SIGNAL_BUY)
      broker_better = (broker_sl > local_sl);
   else
      broker_better = (broker_sl < local_sl);

   if(broker_better)
     {
      Print("[V20][POSITION] BROKER_SL_BETTER | local=", DoubleToString(local_sl, g_digits),
            " | broker=", DoubleToString(broker_sl, g_digits), " | adopting broker SL");
      g_position.current_sl = broker_sl;
      PositionManager_SaveState();
     }
   else
     {
      Print("[V20][POSITION] BROKER_SL_WORSE_OR_EXTERNAL | local=", DoubleToString(local_sl, g_digits),
            " | broker=", DoubleToString(broker_sl, g_digits),
            " | keeping local intent; trail may restore");
      // Do not silently adopt worse protection
     }
  }

bool PositionManager_SyncAndDetectExternalClose()
  {
   if(!g_position.is_open) return false;

   if(!PositionSelectByTicket(g_position.ticket))
     {
      g_position.is_open = false;
      return true;
     }

   double broker_sl = PositionGetDouble(POSITION_SL);
   if(MathAbs(broker_sl - g_position.current_sl) > (g_point * 0.5) && g_position.current_sl != 0)
     {
      // The SL at the broker differs from what V20 last set - since only
      // V20's magic number should touch this position, this indicates
      // external modification (Audit #45).
      Print("[V20][POSITION] External SL modification detected | expected=",
            DoubleToString(g_position.current_sl, g_digits), " | broker=", DoubleToString(broker_sl, g_digits));
     }
   g_position.current_sl = broker_sl;
   g_position.entry_price = PositionGetDouble(POSITION_PRICE_OPEN); // refresh authoritative broker fields (Audit #44)
   return false;
  }

void PositionManager_MarkClosed()
  {
   ZeroMemory(g_position);
   g_position.is_open = false;
   PositionManager_SaveState(); // deletes the state file since is_open is now false
  }

#endif // V20_POSITION_MANAGER_MQH
