//+------------------------------------------------------------------+
//| StructureEngine.mqh                                                 |
//| Owns: swings, HH/HL/LH/LL classification, market structure state.  |
//| Rulebook Sec 7-12.                                                  |
//| Revised per V20_IMPLEMENTATION_AUDIT.md #1, #2, #3, #51, #55.       |
//|                                                                       |
//| Fix for Audit #1: full chronological swing history is kept (bounded |
//| ring buffer), not just "last + prev". Anchor selection (#3) and     |
//| market-state derivation (#2) now query this history directly, so a  |
//| valid earlier HL/LH can never silently disappear because a later    |
//| swing happened to classify as LL/HH.                                 |
//+------------------------------------------------------------------+
#ifndef V20_STRUCTURE_ENGINE_MQH
#define V20_STRUCTURE_ENGINE_MQH

#include "CandleEngine.mqh"
#include "../Core/V20Types.mqh"

StructureMemory g_struct;

void StructureEngine_Init()
  {
   ZeroMemory(g_struct);
   g_struct.state      = MARKET_NEUTRAL;
   g_struct.prev_state = MARKET_NEUTRAL;
   g_struct.next_swing_id  = 1;
   g_struct.next_bos_id    = 1;
   g_struct.next_sweep_id  = 1;
   g_struct.next_signal_id = 1;
   g_struct.swing_high_count = 0;
   g_struct.swing_low_count  = 0;
  }

//+------------------------------------------------------------------+
//| Strict swing-high/low checks (Rulebook Sec 7-8).                   |
//+------------------------------------------------------------------+
bool StructureEngine_IsSwingHigh(const int candidateIndex, const int leftBars, const int rightBars)
  {
   double ch = Candle_High(candidateIndex);
   for(int j = candidateIndex - rightBars; j <= candidateIndex - 1; j++)
      if(Candle_High(j) >= ch) return false;
   for(int j = candidateIndex + 1; j <= candidateIndex + leftBars; j++)
      if(Candle_High(j) >= ch) return false;
   return true;
  }

bool StructureEngine_IsSwingLow(const int candidateIndex, const int leftBars, const int rightBars)
  {
   double cl = Candle_Low(candidateIndex);
   for(int j = candidateIndex - rightBars; j <= candidateIndex - 1; j++)
      if(Candle_Low(j) <= cl) return false;
   for(int j = candidateIndex + 1; j <= candidateIndex + leftBars; j++)
      if(Candle_Low(j) <= cl) return false;
   return true;
  }

//+------------------------------------------------------------------+
//| History append helpers (bounded ring buffer, Audit #1 fix).         |
//+------------------------------------------------------------------+
void StructureEngine_AppendSwingHigh(const SwingPoint &sp)
  {
   if(g_struct.swing_high_count < V20_SWING_HISTORY_MAX)
     {
      g_struct.swing_highs[g_struct.swing_high_count] = sp;
      g_struct.swing_high_count++;
     }
   else
     {
      // Shift left, drop oldest - bounded memory, oldest history least useful.
      for(int i = 1; i < V20_SWING_HISTORY_MAX; i++)
         g_struct.swing_highs[i-1] = g_struct.swing_highs[i];
      g_struct.swing_highs[V20_SWING_HISTORY_MAX-1] = sp;
     }
  }

void StructureEngine_AppendSwingLow(const SwingPoint &sp)
  {
   if(g_struct.swing_low_count < V20_SWING_HISTORY_MAX)
     {
      g_struct.swing_lows[g_struct.swing_low_count] = sp;
      g_struct.swing_low_count++;
     }
   else
     {
      for(int i = 1; i < V20_SWING_HISTORY_MAX; i++)
         g_struct.swing_lows[i-1] = g_struct.swing_lows[i];
      g_struct.swing_lows[V20_SWING_HISTORY_MAX-1] = sp;
     }
  }

//+------------------------------------------------------------------+
//| Query API (Audit #1/#3 required interface).                        |
//+------------------------------------------------------------------+
bool StructureEngine_GetLatestSwingHigh(SwingPoint &out)
  {
   if(g_struct.swing_high_count <= 0) return false;
   out = g_struct.swing_highs[g_struct.swing_high_count - 1];
   return true;
  }

bool StructureEngine_GetLatestSwingLow(SwingPoint &out)
  {
   if(g_struct.swing_low_count <= 0) return false;
   out = g_struct.swing_lows[g_struct.swing_low_count - 1];
   return true;
  }

//| Latest confirmed swing high classified HH, scanning history backward.
bool StructureEngine_GetLatestValidHH(SwingPoint &out)
  {
   for(int i = g_struct.swing_high_count - 1; i >= 0; i--)
      if(g_struct.swing_highs[i].swing_class == SWING_CLASS_HH)
        { out = g_struct.swing_highs[i]; return true; }
   return false;
  }

//| Latest confirmed swing high classified LH.
bool StructureEngine_GetLatestValidLH(SwingPoint &out)
  {
   for(int i = g_struct.swing_high_count - 1; i >= 0; i--)
      if(g_struct.swing_highs[i].swing_class == SWING_CLASS_LH)
        { out = g_struct.swing_highs[i]; return true; }
   return false;
  }

//| Latest confirmed swing low classified HL.
bool StructureEngine_GetLatestValidHL(SwingPoint &out)
  {
   for(int i = g_struct.swing_low_count - 1; i >= 0; i--)
      if(g_struct.swing_lows[i].swing_class == SWING_CLASS_HL)
        { out = g_struct.swing_lows[i]; return true; }
   return false;
  }

//| Latest confirmed swing low classified LL.
bool StructureEngine_GetLatestValidLL(SwingPoint &out)
  {
   for(int i = g_struct.swing_low_count - 1; i >= 0; i--)
      if(g_struct.swing_lows[i].swing_class == SWING_CLASS_LL)
        { out = g_struct.swing_lows[i]; return true; }
   return false;
  }

//| Find a swing high by id (used for BOS re-fire prevention, Audit #7).
bool StructureEngine_FindSwingHighById(const long id, SwingPoint &out)
  {
   for(int i = g_struct.swing_high_count - 1; i >= 0; i--)
      if(g_struct.swing_highs[i].id == id) { out = g_struct.swing_highs[i]; return true; }
   return false;
  }

bool StructureEngine_FindSwingLowById(const long id, SwingPoint &out)
  {
   for(int i = g_struct.swing_low_count - 1; i >= 0; i--)
      if(g_struct.swing_lows[i].id == id) { out = g_struct.swing_lows[i]; return true; }
   return false;
  }

//+------------------------------------------------------------------+
//| Classify a new swing against the previous confirmed swing of the   |
//| same type (Rulebook Sec 10). Uses the history, not a single slot,  |
//| so an equal-swing (SWING_CLASS_NONE) never corrupts memory of what |
//| the last genuinely classified swing was (Audit #2 contributing     |
//| cause).                                                              |
//+------------------------------------------------------------------+
ENUM_SWING_CLASS StructureEngine_ClassifyHigh(const double new_price)
  {
   SwingPoint prev;
   if(!StructureEngine_GetLatestSwingHigh(prev)) return SWING_CLASS_NONE;
   if(new_price > prev.price) return SWING_CLASS_HH;
   if(new_price < prev.price) return SWING_CLASS_LH;
   return SWING_CLASS_NONE;
  }

ENUM_SWING_CLASS StructureEngine_ClassifyLow(const double new_price)
  {
   SwingPoint prev;
   if(!StructureEngine_GetLatestSwingLow(prev)) return SWING_CLASS_NONE;
   if(new_price > prev.price) return SWING_CLASS_HL;
   if(new_price < prev.price) return SWING_CLASS_LL;
   return SWING_CLASS_NONE;
  }

//+------------------------------------------------------------------+
//| Market state (Rulebook Sec 11). Audit #2 fix: derived from the      |
//| latest NON-NONE classified high/low found anywhere in history       |
//| (via the query functions above), not a single mutable "last" slot   |
//| that an equal-swing could silently corrupt.                         |
//+------------------------------------------------------------------+
void StructureEngine_UpdateMarketState()
  {
   SwingPoint latest_high, latest_low;
   bool have_high = StructureEngine_GetLatestSwingHigh(latest_high);
   bool have_low  = StructureEngine_GetLatestSwingLow(latest_low);

   ENUM_MARKET_STATE new_state;
   bool have_both_classified = have_high && have_low &&
                               latest_high.swing_class != SWING_CLASS_NONE &&
                               latest_low.swing_class  != SWING_CLASS_NONE;

   if(!have_both_classified)
     {
      new_state = MARKET_NEUTRAL;
     }
   else if(latest_high.swing_class == SWING_CLASS_HH && latest_low.swing_class == SWING_CLASS_HL)
     {
      new_state = MARKET_BULLISH;
     }
   else if(latest_high.swing_class == SWING_CLASS_LH && latest_low.swing_class == SWING_CLASS_LL)
     {
      new_state = MARKET_BEARISH;
     }
   else
     {
      if(g_struct.state == MARKET_BULLISH || g_struct.state == MARKET_BEARISH)
         new_state = MARKET_TRANSITION;
      else
         new_state = MARKET_NEUTRAL;
     }

   if(new_state != g_struct.state)
     {
      Print("[V20][STRUCTURE] State change | ", EnumToString(g_struct.state), " -> ", EnumToString(new_state));
      g_struct.prev_state = g_struct.state;
      g_struct.state      = new_state;
     }
  }

//+------------------------------------------------------------------+
//| Called once per new bar. Detects at most one new swing high and    |
//| one new swing low, appends to history, refreshes market state.     |
//+------------------------------------------------------------------+
void StructureEngine_OnNewBar(const int leftBars, const int rightBars)
  {
   int candidateIndex = 1 + rightBars;
   int need_bars = candidateIndex + leftBars + 1;
   if(Candle_Bars() < need_bars)
     {
      Print("[V20][STRUCTURE] Insufficient bars for swing confirmation (need ", need_bars, ")");
      return;
     }

   if(StructureEngine_IsSwingHigh(candidateIndex, leftBars, rightBars))
     {
      double price = Candle_High(candidateIndex);
      ENUM_SWING_CLASS cls = StructureEngine_ClassifyHigh(price);

      SwingPoint sp;
      sp.id                   = g_struct.next_swing_id++;
      sp.swing_type           = SWING_HIGH;
      sp.price                = price;
      sp.candle_time          = Candle_Time(candidateIndex);
      sp.confirmation_time    = TimeCurrent();
      sp.bar_index_at_confirm = candidateIndex;
      sp.swing_class          = cls;

      StructureEngine_AppendSwingHigh(sp);

      Print("[V20][STRUCTURE] Swing High confirmed | id=", sp.id, " | price=", DoubleToString(price, g_digits),
            " | class=", EnumToString(cls), " | time=", TimeToString(sp.candle_time));
     }

   if(StructureEngine_IsSwingLow(candidateIndex, leftBars, rightBars))
     {
      double price = Candle_Low(candidateIndex);
      ENUM_SWING_CLASS cls = StructureEngine_ClassifyLow(price);

      SwingPoint sp;
      sp.id                   = g_struct.next_swing_id++;
      sp.swing_type           = SWING_LOW;
      sp.price                = price;
      sp.candle_time          = Candle_Time(candidateIndex);
      sp.confirmation_time    = TimeCurrent();
      sp.bar_index_at_confirm = candidateIndex;
      sp.swing_class          = cls;

      StructureEngine_AppendSwingLow(sp);

      Print("[V20][STRUCTURE] Swing Low confirmed | id=", sp.id, " | price=", DoubleToString(price, g_digits),
            " | class=", EnumToString(cls), " | time=", TimeToString(sp.candle_time));
     }

   StructureEngine_UpdateMarketState();
  }

#endif // V20_STRUCTURE_ENGINE_MQH
