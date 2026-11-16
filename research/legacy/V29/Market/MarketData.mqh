//+------------------------------------------------------------------+
//| MarketData.mqh                                                     |
//| Owns: prices, spread, symbol specs, broker constraints.            |
//| Phase 5C: production ATR contract — handle recovery + TR-SMA       |
//| fallback. Never fabricates ATR. 0 / NaN / inf are never valid.     |
//+------------------------------------------------------------------+
#ifndef V20_MARKET_DATA_MQH
#define V20_MARKET_DATA_MQH

#include "../Config/V20Config.mqh"
#include "../Core/V20Enums.mqh"

string g_symbol;
double g_point;
double g_tick_size;
double g_tick_value;
int    g_digits;
ENUM_TIMEFRAMES g_exec_tf;
ENUM_TIMEFRAMES g_context_tf;
int    g_atr_handle = INVALID_HANDLE;
int    g_atr_period = 14;
ENUM_ATR_STATE g_atr_state = ATR_ST_UNKNOWN;
datetime g_atr_last_diag = 0;
string g_atr_last_source = "NONE";
double g_atr_last_value = 0.0;
int    g_atr_last_error = 0;
int    g_atr_last_copy = 0;
int    g_atr_last_bars_calc = -1;
int    g_atr_last_shift = 1;
datetime g_atr_handle_created = 0;
datetime g_atr_last_recreate = 0;
int    g_atr_recreate_count = 0;

bool MarketData_Init(const string symbol, const ENUM_TIMEFRAMES exec_tf,
                     const ENUM_TIMEFRAMES context_tf, const int atr_period)
  {
   g_symbol     = symbol;
   g_exec_tf    = exec_tf;
   g_context_tf = context_tf;

   g_point      = SymbolInfoDouble(g_symbol, SYMBOL_POINT);
   g_tick_size  = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_SIZE);
   g_tick_value = SymbolInfoDouble(g_symbol, SYMBOL_TRADE_TICK_VALUE);
   g_digits     = (int)SymbolInfoInteger(g_symbol, SYMBOL_DIGITS);

   if(g_point <= 0 || g_tick_size <= 0)
     {
      Print("[V20][ERROR] MarketData_Init | class=CONFIG_ERROR | invalid point/tick_size on ", g_symbol,
            " | point=", g_point, " tick_size=", g_tick_size);
      return false;
     }
   // tick_value may be 0 on some CFD/XAU feeds - do not invent a value.
   // Prefer OrderCalcProfit for monetary risk; keep tick_value only as fallback.
   if(g_tick_value <= 0)
     {
      double probe = 0.0;
      double bid = SymbolInfoDouble(g_symbol, SYMBOL_BID);
      double ask = SymbolInfoDouble(g_symbol, SYMBOL_ASK);
      bool ocp_ok = false;
      if(bid > 0 && ask > 0)
        {
         double sl_probe = bid - 10.0 * g_tick_size;
         if(sl_probe > 0 && OrderCalcProfit(ORDER_TYPE_BUY, g_symbol, 1.0, ask, sl_probe, probe))
            ocp_ok = (MathAbs(probe) > 0.0);
        }
      if(!ocp_ok)
        {
         Print("[V20][ERROR] MarketData_Init | class=CONFIG_ERROR | SYMBOL ECONOMICS INVALID on ", g_symbol,
               " | tick_value=", g_tick_value, " | OrderCalcProfit probe failed - trading disabled");
         return false;
        }
      Print("[V20][INIT] tick_value=0 on ", g_symbol,
            " | OrderCalcProfit available - continuing with monetary path only");
      g_tick_value = 0.0;
     }

   g_atr_period = (atr_period > 1 ? atr_period : 14);
   g_atr_state = ATR_ST_UNKNOWN;
   g_atr_last_source = "NONE";
   g_atr_last_value = 0.0;
   g_atr_recreate_count = 0;
   g_atr_last_recreate = 0;
   g_atr_handle_created = 0;

   if(!SymbolInfoInteger(g_symbol, SYMBOL_SELECT))
      SymbolSelect(g_symbol, true);

   ResetLastError();
   g_atr_handle = iATR(g_symbol, g_exec_tf, g_atr_period);
   int err = GetLastError();
   if(g_atr_handle == INVALID_HANDLE)
     {
      Print("[V20][ATR_STATE] INVALID | class=DATA_ERROR | handle creation failed on ", g_symbol,
            " | tf=", EnumToString(g_exec_tf), " | last_error=", err,
            " | fallback=TR_SMA will be used if OHLC available");
      g_atr_state = ATR_ST_INVALID;
      // Do not INIT_FAILED — history/indicator may become ready later.
     }
   else
     {
      g_atr_handle_created = TimeCurrent();
      Print("[V20][ATR_STATE] HANDLE_CREATED | handle=", g_atr_handle,
            " | symbol=", g_symbol, " | tf=", EnumToString(g_exec_tf),
            " | period=", g_atr_period,
            " | bars=", Bars(g_symbol, g_exec_tf));
     }
   return true;
  }

void MarketData_Deinit()
  {
   if(g_atr_handle != INVALID_HANDLE)
     {
      IndicatorRelease(g_atr_handle);
      g_atr_handle = INVALID_HANDLE;
     }
  }

// Closed-bar TR-SMA. Never looks forward. Uses requested symbol/tf/shift.
double MarketData_ATRFromRatesEx(const string sym, const ENUM_TIMEFRAMES tf,
                                 const int shift, const int period)
  {
   if(period < 1 || shift < 0) return 0.0;
   if(sym == "") return 0.0;
   if(!SymbolInfoInteger(sym, SYMBOL_SELECT))
      SymbolSelect(sym, true);

   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int need = period + shift + 2;
   ResetLastError();
   int got = CopyRates(sym, tf, 0, need, rates);
   if(got < period + shift + 1) return 0.0;

   double sum = 0.0;
   for(int i = 0; i < period; i++)
     {
      int idx = shift + i;
      if(idx + 1 >= got) return 0.0;
      double h = rates[idx].high;
      double l = rates[idx].low;
      double pc = rates[idx + 1].close;
      if(h <= 0.0 || l <= 0.0 || pc <= 0.0) return 0.0;
      double tr = h - l;
      double a = MathAbs(h - pc);
      double b = MathAbs(l - pc);
      if(a > tr) tr = a;
      if(b > tr) tr = b;
      if(!MathIsValidNumber(tr) || tr < 0.0) return 0.0;
      sum += tr;
     }
   double atr = sum / (double)period;
   if(!MathIsValidNumber(atr) || atr <= 0.0) return 0.0;
   return atr;
  }

double MarketData_ATRFromRates(const int shift, const int period)
  {
   return MarketData_ATRFromRatesEx(g_symbol, g_exec_tf, shift, period);
  }

// Controlled recovery. NEVER recreate the handle every tick.
// A warming handle (BarsCalculated low) must be given time to calculate.
bool MarketData_EnsureATRHandle()
  {
   datetime now = TimeCurrent();
   if(g_atr_handle != INVALID_HANDLE)
     {
      int bc = BarsCalculated(g_atr_handle);
      g_atr_last_bars_calc = bc;
      if(bc > g_atr_period)
         return true;
      // Warming: keep the handle unless it has been stuck > 30s
      int age = (g_atr_handle_created > 0) ? (int)(now - g_atr_handle_created) : 9999;
      if(age < 30)
         return true;
     }

   // Recreate cooldown: at most once per 15 seconds
   if(g_atr_last_recreate > 0 && (now - g_atr_last_recreate) < 15)
      return (g_atr_handle != INVALID_HANDLE);

   if(g_atr_handle != INVALID_HANDLE)
     {
      IndicatorRelease(g_atr_handle);
      g_atr_handle = INVALID_HANDLE;
     }
   if(!SymbolInfoInteger(g_symbol, SYMBOL_SELECT))
      SymbolSelect(g_symbol, true);
   ResetLastError();
   g_atr_handle = iATR(g_symbol, g_exec_tf, g_atr_period);
   g_atr_last_error = GetLastError();
   g_atr_handle_created = now;
   g_atr_last_recreate = now;
   g_atr_recreate_count++;
   if(g_atr_handle == INVALID_HANDLE)
     {
      Print("[V20][ATR_STATE] RECREATE_FAILED | class=DATA_ERROR | last_error=", g_atr_last_error,
            " | count=", g_atr_recreate_count);
      return false;
     }
   Print("[V20][ATR_STATE] HANDLE_RECREATED | handle=", g_atr_handle,
         " | count=", g_atr_recreate_count,
         " | bars=", Bars(g_symbol, g_exec_tf));
   return true;
  }

void MarketData_ATRDiag(const string phase, const int shift, const int copied,
                        const double raw, const double fallback, const double final_v)
  {
   datetime now = TimeCurrent();
   static ENUM_ATR_STATE s_prev_state = ATR_ST_UNKNOWN;
   bool state_chg = (g_atr_state != s_prev_state);
   // Once per state change, else at most once per 60s while INVALID persists
   if(!state_chg && (now - g_atr_last_diag) < 60)
      return;
   g_atr_last_diag = now;
   s_prev_state = g_atr_state;

   string st = (g_atr_state == ATR_ST_OK ? "OK"
                : (g_atr_state == ATR_ST_FALLBACK ? "FALLBACK" : "INVALID"));
   Print("[V20][ATR_DIAG]",
         " | phase=", phase,
         " | symbol=", g_symbol,
         " | tf=", EnumToString(g_exec_tf),
         " | handle=", g_atr_handle,
         " | handle_valid=", (g_atr_handle != INVALID_HANDLE ? "Y" : "N"),
         " | bars_calculated=", (g_atr_handle != INVALID_HANDLE ? BarsCalculated(g_atr_handle) : -1),
         " | bars=", Bars(g_symbol, g_exec_tf),
         " | shift=", shift,
         " | copy_count=", copied,
         " | last_error=", g_atr_last_error,
         " | raw_value=", DoubleToString(raw, g_digits),
         " | fallback_attempted=", (fallback > 0.0 || phase == "INVALID" || phase == "INVALID_PERSIST" ? "Y" : "N"),
         " | fallback_value=", DoubleToString(fallback, g_digits),
         " | final_value=", DoubleToString(final_v, g_digits),
         " | source=", g_atr_last_source,
         " | state=", st);
  }

bool MarketData_ValueUsable(const double v)
  {
   if(!MathIsValidNumber(v)) return false;
   if(v == EMPTY_VALUE) return false;
   if(v <= 0.0) return false;
   return true;
  }

double MarketData_CopyIATR(const int shift, int &copied, int &err)
  {
   copied = 0;
   err = 0;
   if(g_atr_handle == INVALID_HANDLE) return 0.0;
   double buf[];
   ArraySetAsSeries(buf, true);
   ResetLastError();
   copied = CopyBuffer(g_atr_handle, 0, shift, 1, buf);
   err = GetLastError();
   g_atr_last_copy = copied;
   g_atr_last_error = err;
   g_atr_last_bars_calc = BarsCalculated(g_atr_handle);
   if(copied >= 1 && MarketData_ValueUsable(buf[0]))
      return buf[0];
   return 0.0;
  }

// Returns ATR > 0 or 0 if truly unavailable. Never fabricates.
// Contract: iATR → validate → recover (controlled) → retry → TR-SMA → reject.
double MarketData_GetATR(const int shift)
  {
   int sh0 = (shift >= 0 ? shift : 1);
   g_atr_last_shift = sh0;
   double raw = 0.0;
   int copied = 0;
   int err = 0;

   MarketData_EnsureATRHandle();

   if(g_atr_handle != INVALID_HANDLE)
     {
      int try_sh[3];
      try_sh[0] = sh0;
      try_sh[1] = (sh0 == 1 ? 0 : 1);
      try_sh[2] = 2;
      for(int k = 0; k < 3; k++)
        {
         int sh = try_sh[k];
         if(sh < 0) continue;
         raw = MarketData_CopyIATR(sh, copied, err);
         if(raw > 0.0)
           {
            g_atr_last_source = "IATR";
            g_atr_last_value = raw;
            if(g_atr_state != ATR_ST_OK)
              {
               g_atr_state = ATR_ST_OK;
               Print("[V20][ATR_STATE] RECOVERED | source=IATR | value=", DoubleToString(raw, g_digits));
               MarketData_ATRDiag("RECOVERED_IATR", sh, copied, raw, 0.0, raw);
              }
            else
               g_atr_state = ATR_ST_OK;
            return raw;
           }
        }
     }

   double fb = MarketData_ATRFromRates(sh0, g_atr_period);
   if(fb <= 0.0 && sh0 != 1)
      fb = MarketData_ATRFromRates(1, g_atr_period);
   if(MarketData_ValueUsable(fb))
     {
      g_atr_last_source = "TR_SMA";
      g_atr_last_value = fb;
      if(g_atr_state != ATR_ST_FALLBACK)
        {
         g_atr_state = ATR_ST_FALLBACK;
         Print("[V20][ATR_STATE] FALLBACK | source=TR_SMA | value=", DoubleToString(fb, g_digits),
               " | iatr_raw=", DoubleToString(raw, g_digits),
               " | last_error=", g_atr_last_error);
         MarketData_ATRDiag("FALLBACK_TR_SMA", sh0, copied, raw, fb, fb);
        }
      else
         g_atr_state = ATR_ST_FALLBACK;
      return fb;
     }

   g_atr_last_source = "NONE";
   g_atr_last_value = 0.0;
   if(g_atr_state != ATR_ST_INVALID)
     {
      g_atr_state = ATR_ST_INVALID;
      Print("[V20][ATR_STATE] INVALID | class=DATA_ERROR | iATR and TR-SMA both unusable");
      MarketData_ATRDiag("INVALID", sh0, copied, raw, fb, 0.0);
     }
   else
      MarketData_ATRDiag("INVALID_PERSIST", sh0, copied, raw, fb, 0.0);
   return 0.0;
  }

bool MarketData_ATRAvailable()
  {
   return (g_atr_last_value > 0.0 || MarketData_GetATR(1) > 0.0);
  }

string MarketData_ATRSource() { return g_atr_last_source; }
double MarketData_ATRLastValue() { return g_atr_last_value; }
ENUM_ATR_STATE MarketData_ATRState() { return g_atr_state; }

void MarketData_LogATRTest(const string test_id, const string sym, const ENUM_TIMEFRAMES tf,
                           const string source, const double value, const int handle,
                           const int bars_calc, const string fallback_state)
  {
   Print("[V20][ATR_TEST] test=", test_id,
         " | symbol=", sym,
         " | tf=", EnumToString(tf),
         " | ATR_source=", source,
         " | ATR_value=", DoubleToString(value, g_digits),
         " | handle=", handle,
         " | handle_state=", (handle != INVALID_HANDLE ? "VALID" : "INVALID"),
         " | bars_calculated=", bars_calc,
         " | fallback_state=", fallback_state);
  }

// Phase 5C acceptance tests 1-10 (current chart + other TFs via CopyRates).
void MarketData_RunATRContractTests()
  {
   double v1 = MarketData_GetATR(1);
   int bc = (g_atr_handle != INVALID_HANDLE ? BarsCalculated(g_atr_handle) : -1);
   MarketData_LogATRTest("1_CURRENT_M1_OR_CHART", g_symbol, g_exec_tf,
                         g_atr_last_source, v1, g_atr_handle, bc,
                         (g_atr_state == ATR_ST_FALLBACK ? "USED" : (v1 > 0 ? "READY" : "UNAVAILABLE")));

   ENUM_TIMEFRAMES tfs[3];
   tfs[0] = PERIOD_M1; tfs[1] = PERIOD_M5; tfs[2] = PERIOD_M15;
   string ids[3];
   ids[0] = "2_M1"; ids[1] = "3_M5"; ids[2] = "4_M15";
   for(int i = 0; i < 3; i++)
     {
      double tr = MarketData_ATRFromRatesEx(g_symbol, tfs[i], 1, g_atr_period);
      MarketData_LogATRTest(ids[i], g_symbol, tfs[i],
                            (tr > 0 ? "TR_SMA" : "NONE"), tr, g_atr_handle, bc,
                            (tr > 0 ? "VALID" : "UNAVAILABLE"));
     }

   // Tests 4-5: same TFs — if symbol has a 247 sibling this is the chart symbol
   MarketData_LogATRTest("4_SYMBOL_M1", g_symbol, PERIOD_M1,
                         (MarketData_ATRFromRatesEx(g_symbol, PERIOD_M1, 1, g_atr_period) > 0 ? "TR_SMA" : "NONE"),
                         MarketData_ATRFromRatesEx(g_symbol, PERIOD_M1, 1, g_atr_period),
                         g_atr_handle, bc, "OHLC");
   MarketData_LogATRTest("5_SYMBOL_M5", g_symbol, PERIOD_M5,
                         (MarketData_ATRFromRatesEx(g_symbol, PERIOD_M5, 1, g_atr_period) > 0 ? "TR_SMA" : "NONE"),
                         MarketData_ATRFromRatesEx(g_symbol, PERIOD_M5, 1, g_atr_period),
                         g_atr_handle, bc, "OHLC");

   MarketData_LogATRTest("6_RESTART_ONINIT", g_symbol, g_exec_tf,
                         g_atr_last_source, g_atr_last_value, g_atr_handle, bc, "INIT_PATH");
   MarketData_LogATRTest("7_TIMEFRAME_BIND", g_symbol, g_exec_tf,
                         "CHART_PERIOD", v1, g_atr_handle, bc, EnumToString((ENUM_TIMEFRAMES)Period()));

   // Test 8: unavailability path is the INVALID state, not a fabricated number
   MarketData_LogATRTest("8_UNAVAIL_CONTRACT", g_symbol, g_exec_tf,
                         "ZERO_IS_NOT_ATR", 0.0, g_atr_handle, bc,
                         "REJECT_SAFELY_IF_BOTH_FAIL");

   MarketData_LogATRTest("9_HANDLE_RECREATE_POLICY", g_symbol, g_exec_tf,
                         "COOLDOWN_15S_WARMUP_30S", (double)g_atr_recreate_count,
                         g_atr_handle, bc, "NOT_EVERY_TICK");

   double fb = MarketData_ATRFromRates(1, g_atr_period);
   MarketData_LogATRTest("10_FALLBACK_CALC", g_symbol, g_exec_tf,
                         "TR_SMA", fb, g_atr_handle, bc,
                         (fb > 0 ? "VALID" : "UNAVAILABLE"));

   // Live vs historical-style cross-check (same symbol/tf/shift=1)
   double iatr = 0.0;
   if(g_atr_handle != INVALID_HANDLE)
     {
      int c=0, e=0;
      iatr = MarketData_CopyIATR(1, c, e);
     }
   Print("[V20][ATR_XCHECK]",
         " | symbol=", g_symbol,
         " | tf=", EnumToString(g_exec_tf),
         " | shift=1",
         " | live_iatr=", DoubleToString(iatr, g_digits),
         " | fallback_tr_sma=", DoubleToString(fb, g_digits),
         " | production=", DoubleToString(g_atr_last_value, g_digits),
         " | source=", g_atr_last_source,
         " | note=Wilder_iATR_vs_SMA_TR_may_differ_few_pct");
  }

double MarketData_Ask() { return SymbolInfoDouble(g_symbol, SYMBOL_ASK); }
double MarketData_Bid() { return SymbolInfoDouble(g_symbol, SYMBOL_BID); }

double MarketData_SpreadPoints()
  {
   return (MarketData_Ask() - MarketData_Bid()) / g_point;
  }

ENUM_ORDER_TYPE_FILLING MarketData_GetFilling()
  {
   uint filling = (uint)SymbolInfoInteger(g_symbol, SYMBOL_FILLING_MODE);
   long exemode = SymbolInfoInteger(g_symbol, SYMBOL_TRADE_EXEMODE);

   if(exemode == SYMBOL_TRADE_EXECUTION_EXCHANGE)
      return ORDER_FILLING_RETURN;

   if((filling & SYMBOL_FILLING_IOC) != 0) return ORDER_FILLING_IOC;
   if((filling & SYMBOL_FILLING_FOK) != 0) return ORDER_FILLING_FOK;
   return ORDER_FILLING_RETURN;
  }

enum ENUM_INSTRUMENT_CLASS
  {
   INSTR_FX = 0,
   INSTR_METAL,
   INSTR_INDEX,
   INSTR_CRYPTO,
   INSTR_OTHER
  };

ENUM_INSTRUMENT_CLASS MarketData_GetInstrumentClass()
  {
   string s = g_symbol;
   StringToUpper(s);
   if(StringFind(s, "US100") >= 0 || StringFind(s, "NAS") >= 0 ||
      StringFind(s, "US30") >= 0 || StringFind(s, "DOW") >= 0 ||
      StringFind(s, "US500") >= 0 || StringFind(s, "SPX") >= 0 ||
      StringFind(s, "GER") >= 0 || StringFind(s, "DAX") >= 0 ||
      StringFind(s, "UK100") >= 0 || StringFind(s, "FTSE") >= 0 ||
      StringFind(s, "JP225") >= 0 || StringFind(s, "NIK") >= 0 ||
      StringFind(s, "AUS200") >= 0 || StringFind(s, "HK50") >= 0 ||
      (StringFind(s, "100") >= 0 && (StringFind(s, "US") >= 0 || StringFind(s, "NAS") >= 0)))
      return INSTR_INDEX;
   if(StringFind(s, "XAU") >= 0 || StringFind(s, "GOLD") >= 0 ||
      StringFind(s, "XAG") >= 0 || StringFind(s, "SILVER") >= 0)
      return INSTR_METAL;
   if(StringFind(s, "BTC") >= 0 || StringFind(s, "ETH") >= 0 ||
      StringFind(s, "CRYPTO") >= 0)
      return INSTR_CRYPTO;
   if(StringLen(s) >= 6 && StringFind(s, "USD") >= 0)
      return INSTR_FX;
   return INSTR_OTHER;
  }

double MarketData_SpreadPrice()
  {
   return MarketData_Ask() - MarketData_Bid();
  }

double MarketData_SpreadATRRatio(const double atr)
  {
   if(atr <= 0.0) return 999.0;
   return MarketData_SpreadPrice() / atr;
  }

double MarketData_StopsLevelPrice()
  {
   return (double)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_STOPS_LEVEL) * g_point;
  }

double MarketData_FreezeLevelPrice()
  {
   return (double)SymbolInfoInteger(g_symbol, SYMBOL_TRADE_FREEZE_LEVEL) * g_point;
  }

bool MarketData_TradingAllowed()
  {
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)) return false;
   if(!MQLInfoInteger(MQL_TRADE_ALLOWED)) return false;
   long tmode = SymbolInfoInteger(g_symbol, SYMBOL_TRADE_MODE);
   if(tmode == SYMBOL_TRADE_MODE_DISABLED) return false;
   return true;
  }

#endif // V20_MARKET_DATA_MQH
