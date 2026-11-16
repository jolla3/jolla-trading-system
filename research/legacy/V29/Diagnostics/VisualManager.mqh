//+------------------------------------------------------------------+
//| VisualManager.mqh                                                    |
//| Retained from legacy per Legacy Audit ("RETAIN", no strategy impact).|
//+------------------------------------------------------------------+
#ifndef V20_VISUAL_MANAGER_MQH
#define V20_VISUAL_MANAGER_MQH

// Defensive include: this file uses Inp* config variables directly.
#include "../Config/V20Config.mqh"
#include "../Market/MarketData.mqh"

void VisualManager_DrawEntry(const double price, const int direction, const ulong ticket)
  {
   if(!InpShowArrows) return;

   datetime now = TimeCurrent();
   string name = "V20_" + g_symbol + "_" + IntegerToString((long)ticket) + "_Entry";
   ObjectCreate(0, name, OBJ_ARROW, 0, now, price);
   ObjectSetInteger(0, name, OBJPROP_ARROWCODE, (direction == SIGNAL_BUY) ? 233 : 234);
   ObjectSetInteger(0, name, OBJPROP_COLOR, (direction == SIGNAL_BUY) ? InpBuyColor : InpSellColor);
   ChartRedraw(0);
  }

void VisualManager_DrawSL(const double sl_price, const ulong ticket)
  {
   if(!InpShowSLLine) return;

   string name = "V20_" + g_symbol + "_" + IntegerToString((long)ticket) + "_SL";
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_HLINE, 0, 0, sl_price);
   else
      ObjectSetDouble(0, name, OBJPROP_PRICE, sl_price);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clrRed);
   ChartRedraw(0);
  }

void VisualManager_ClearAll()
  {
   ObjectsDeleteAll(0, "V20_" + g_symbol + "_");
   ChartRedraw(0);
  }

#endif // V20_VISUAL_MANAGER_MQH
