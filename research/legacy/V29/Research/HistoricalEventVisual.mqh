//+------------------------------------------------------------------+
//| HistoricalEventVisual.mqh — draws FROM setup/event state only      |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_EVENT_VISUAL_MQH
#define V20_HISTORICAL_EVENT_VISUAL_MQH

#include "HistoricalSetupTypes.mqh"
#include "../Config/V20Config.mqh"

void HistoricalEventVisual_Clear()
  {
   ObjectsDeleteAll(0, "V20HIST_");
   ChartRedraw(0);
  }

void HistoricalEventVisual_DrawEvent(const HistoricalMarketEvent &ev)
  {
   if(!InpShowHistoricalResearch) return;
   if(ev.event_time <= 0) return;

   string pfx = "V20HIST_" + IntegerToString((long)ev.event_id) + "_";

   string ln = pfx + "LVL";
   if(ObjectFind(0, ln) < 0)
      ObjectCreate(0, ln, OBJ_HLINE, 0, 0, ev.liquidity_level);
   ObjectSetDouble(0, ln, OBJPROP_PRICE, ev.liquidity_level);
   ObjectSetInteger(0, ln, OBJPROP_COLOR, clrOrange);
   ObjectSetInteger(0, ln, OBJPROP_STYLE, STYLE_DOT);

   string ar = pfx + "EVT";
   ObjectCreate(0, ar, OBJ_ARROW, 0, ev.event_time, ev.reference_price);
   ObjectSetInteger(0, ar, OBJPROP_ARROWCODE, (ev.sweep_direction == SIGNAL_BUY) ? 233 : 234);
   ObjectSetInteger(0, ar, OBJPROP_COLOR, (ev.sweep_direction == SIGNAL_BUY) ? clrDodgerBlue : clrMagenta);

   string inv = pfx + "INV";
   if(ObjectFind(0, inv) < 0)
      ObjectCreate(0, inv, OBJ_HLINE, 0, 0, ev.invalidation_ref);
   ObjectSetDouble(0, inv, OBJPROP_PRICE, ev.invalidation_ref);
   ObjectSetInteger(0, inv, OBJPROP_COLOR, clrRed);
   ObjectSetInteger(0, inv, OBJPROP_STYLE, STYLE_DASH);

   ChartRedraw(0);
  }

void HistoricalEventVisual_DrawSetup(const HistoricalSetup &setup)
  {
   if(!InpShowHistoricalResearch) return;
   HistoricalEventVisual_DrawEvent(setup.event);
   string pfx = "V20HIST_" + IntegerToString((long)setup.setup_id) + "_";

   if(setup.fvg.present)
     {
      string r = pfx + "FVG";
      datetime t1 = setup.fvg.creation_time;
      datetime t2 = setup.event.event_time;
      if(t2 < t1) { datetime tmp=t1; t1=t2; t2=tmp; }
      if(ObjectFind(0, r) < 0)
         ObjectCreate(0, r, OBJ_RECTANGLE, 0, t1, setup.fvg.upper, t2, setup.fvg.lower);
      ObjectSetInteger(0, r, OBJPROP_COLOR, clrAqua);
      ObjectSetInteger(0, r, OBJPROP_FILL, true);
      ObjectSetInteger(0, r, OBJPROP_BACK, true);
      ObjectSetInteger(0, r, OBJPROP_STYLE, STYLE_SOLID);
     }
   if(setup.ob.present)
     {
      string r = pfx + "OB";
      datetime t1 = setup.ob.creation_time;
      datetime t2 = setup.event.event_time;
      if(t2 < t1) { datetime tmp=t1; t1=t2; t2=tmp; }
      if(ObjectFind(0, r) < 0)
         ObjectCreate(0, r, OBJ_RECTANGLE, 0, t1, setup.ob.high, t2, setup.ob.low);
      ObjectSetInteger(0, r, OBJPROP_COLOR, clrGoldenrod);
      ObjectSetInteger(0, r, OBJPROP_FILL, false);
      ObjectSetInteger(0, r, OBJPROP_BACK, true);
     }
   ChartRedraw(0);
  }

#endif
