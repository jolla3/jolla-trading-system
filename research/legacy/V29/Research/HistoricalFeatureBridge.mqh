//+------------------------------------------------------------------+
//| HistoricalFeatureBridge.mqh — Phase 5C                             |
//| Expose research features to analytics WITHOUT outcome leakage.     |
//| Live trading must never see future_mfe / mae / path labels.        |
//+------------------------------------------------------------------+
#ifndef V20_HISTORICAL_FEATURE_BRIDGE_MQH
#define V20_HISTORICAL_FEATURE_BRIDGE_MQH

#include "HistoricalEventTypes.mqh"
#include "HistoricalSetupTypes.mqh"

struct HistLiveFeature
  {
   long     event_id;
   bool     sweep;
   bool     displacement;
   bool     fvg;
   bool     ob;
   bool     rejection;
   bool     ob_fvg_confluence;
   int      direction;
   // Intentionally NO mfe_r / mae_r / path / bars_to_*
  };

void HistFeature_FromSetup(const HistoricalSetup &setup, HistLiveFeature &f)
  {
   ZeroMemory(f);
   f.event_id = setup.event.event_id;
   f.sweep = setup.event.liquidity_sweep;
   f.displacement = setup.event.displacement;
   f.fvg = setup.fvg.present;
   f.ob = setup.ob.present;
   f.rejection = setup.rejection.detected;
   f.ob_fvg_confluence = (setup.zone_relation == HIST_ZONE_OB_FVG_CONFLUENCE);
   f.direction = setup.event.sweep_direction;
  }

string HistFeature_ComboKey(const HistLiveFeature &f)
  {
   if(f.sweep && f.displacement && f.fvg && f.ob && f.rejection) return "SWEEP+DISP+FVG+OB+REJ";
   if(f.sweep && f.fvg && f.ob) return "SWEEP+FVG+OB";
   if(f.sweep && f.ob) return "SWEEP+OB";
   if(f.sweep && f.fvg) return "SWEEP+FVG";
   if(f.sweep && f.displacement) return "SWEEP+DISP";
   if(f.sweep) return "SWEEP";
   return "OTHER";
  }

void HistFeature_LogLiveSafe(const HistLiveFeature &f)
  {
   Print("[V20][HIST_FEATURE] | id=", f.event_id,
         " | sweep=", (f.sweep ? "Y" : "N"),
         " | displacement=", (f.displacement ? "Y" : "N"),
         " | fvg=", (f.fvg ? "Y" : "N"),
         " | ob=", (f.ob ? "Y" : "N"),
         " | rejection=", (f.rejection ? "Y" : "N"),
         " | confluence=", (f.ob_fvg_confluence ? "Y" : "N"),
         " | combo=", HistFeature_ComboKey(f),
         " | leakage=NONE");
  }

#endif // V20_HISTORICAL_FEATURE_BRIDGE_MQH
