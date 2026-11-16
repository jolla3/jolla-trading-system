//+------------------------------------------------------------------+
//| ThesisCoordinator.mqh — Phase 5C                                   |
//| Orchestrates specialists. Does not replace them.                   |
//| MOMENTUM / NORMAL / FVG / OB / QUALITY contribute — they do not    |
//| independently fight for the order button when a structural         |
//| vehicle is required.                                               |
//+------------------------------------------------------------------+
#ifndef V20_THESIS_COORDINATOR_MQH
#define V20_THESIS_COORDINATOR_MQH

#include "../Config/V20Config.mqh"
#include "../Core/V20Types.mqh"
#include "QualityEngine.mqh"
#include "FVGEngine.mqh"
#include "OrderBlockEngine.mqh"
#include "RejectionEngine.mqh"
#include "../Market/HTFContextEngine.mqh"

struct ThesisAssembly
  {
   bool        ready;
   string      missing;
   TradeThesis thesis;
   CandidateScore vehicle;
  };

void ThesisCoordinator_Clear(ThesisAssembly &a)
  {
   ZeroMemory(a);
   a.ready = false;
   a.missing = "";
   a.thesis.strategy = "";
   a.thesis.entry_reason = "";
   a.thesis.liquidity_source = "";
   a.thesis.htf_context = "";
   a.thesis.structure_event = "";
   a.thesis.zone = "NONE";
   a.thesis.expected_leg = "";
   a.thesis.why_market = "";
   a.thesis.why_direction = "";
   a.thesis.why_level = "";
   a.thesis.why_now = "";
   a.thesis.what_invalidates = "";
   a.thesis.completeness = "INCOMPLETE";
   a.thesis.progression_state = "NO_THESIS";
   a.thesis.geometry_valid = false;
   a.thesis.ready_for_gates = false;
   a.thesis.geometry_reason = "";
   a.thesis.setup_created_time = 0;
   a.thesis.setup_age_bars = 0;
  }

string ThesisCoordinator_Dir(const int d)
  {
   return (d == SIGNAL_BUY ? "BUY" : (d == SIGNAL_SELL ? "SELL" : "NONE"));
  }

string ThesisCoordinator_Strat(const ENUM_ENTRY_TYPE s)
  {
   if(s == ENTRY_BOS) return "BOS";
   if(s == ENTRY_SWEEP) return "SWEEP";
   if(s == ENTRY_MOMENTUM) return "MOMENTUM";
   return "NORMAL";
  }

// FVG + OB same direction, overlapping/adjacent, same displacement bar → zone relation
string ThesisCoordinator_ZoneRelation(const int direction, const double atr,
                                      FVGZone &fvg, OrderBlockZone &ob,
                                      bool &has_fvg, bool &has_ob)
  {
   has_fvg = FVGEngine_HasActive(direction, fvg);
   has_ob  = OrderBlockEngine_HasActive(direction, ob);
   if(has_fvg && has_ob && atr > 0.0)
     {
      double overlap_hi = MathMin(fvg.upper, ob.upper);
      double overlap_lo = MathMax(fvg.lower, ob.lower);
      double gap = (overlap_hi >= overlap_lo) ? 0.0 : (overlap_lo - overlap_hi);
      if(gap <= atr * 0.25)
         return "OB_FVG_SAME_DIRECTION";
      return "OB_AND_FVG_SEPARATE";
     }
   if(has_fvg && has_ob) return "OB_AND_FVG";
   if(has_fvg) return "FVG_ONLY";
   if(has_ob) return "OB_ONLY";
   return "NONE";
  }

bool ThesisCoordinator_Assemble(const CandidateScore &bos, const CandidateScore &sweep,
                                const CandidateScore &ns, const CandidateScore &mom,
                                const bool require_structural, const double atr,
                                ThesisAssembly &out)
  {
   ThesisCoordinator_Clear(out);

   bool need_struct = require_structural && InpUseDailyHTFContext && !InpAllowNormalWithoutSweep;
   CandidateScore veh;
   ZeroMemory(veh);
   veh.valid = false;
   veh.final_score = -1;

   if(need_struct)
     {
      if(bos.valid && bos.final_score > veh.final_score) veh = bos;
      if(sweep.valid && sweep.final_score > veh.final_score) veh = sweep;
      if(!veh.valid)
        {
         out.missing = "LTF_STRUCTURAL_TRIGGER";
         out.thesis.completeness = "INCOMPLETE:LTF_STRUCTURAL_TRIGGER";
         out.thesis.htf_context = HTFContextEngine_BiasString();
         out.thesis.why_market = "HTF context present but no BOS/SWEEP vehicle";
         out.thesis.why_direction = (mom.valid ? ("momentum=" + ThesisCoordinator_Dir(mom.direction))
                                               : (ns.valid ? ("normal=" + ThesisCoordinator_Dir(ns.direction)) : "none"));
         out.thesis.why_level = "no liquidity/structure event this bar";
         out.thesis.why_now = "contributors only — not an entry";
         out.thesis.what_invalidates = "n/a_no_position";
         Print("[V20][THESIS] INCOMPLETE | missing=LTF_STRUCTURAL_TRIGGER",
               " | class=STRATEGY_REJECTION",
               " | htf=", out.thesis.htf_context,
               " | momentum=", (mom.valid ? IntegerToString(mom.final_score) : "n/a"),
               " | normal=", (ns.valid ? IntegerToString(ns.final_score) : "n/a"),
               " | bos=", (bos.valid ? IntegerToString(bos.final_score) : "n/a"),
               " | sweep=", (sweep.valid ? IntegerToString(sweep.final_score) : "n/a"),
               " | vehicle=NONE");
         return false;
        }
     }
   else
     {
      if(bos.valid && bos.final_score > veh.final_score) veh = bos;
      if(sweep.valid && sweep.final_score > veh.final_score) veh = sweep;
      if(ns.valid && ns.final_score > veh.final_score) veh = ns;
      if(mom.valid && mom.final_score > veh.final_score) veh = mom;
      if(!veh.valid)
        {
         out.missing = "NO_CANDIDATE";
         return false;
        }
     }

   out.vehicle = veh;
   out.thesis.strategy = ThesisCoordinator_Strat(veh.strategy);
   out.thesis.direction = veh.direction;
   out.thesis.event_id = veh.event_id;
   out.thesis.vehicle_structural = (veh.strategy == ENTRY_BOS || veh.strategy == ENTRY_SWEEP);
   out.thesis.htf_context = HTFContextEngine_BiasString();
   out.thesis.structure_event = out.thesis.strategy;

   FVGZone fvg; OrderBlockZone ob;
   bool has_fvg=false, has_ob=false;
   out.thesis.zone = ThesisCoordinator_ZoneRelation(veh.direction, atr, fvg, ob, has_fvg, has_ob);
   out.thesis.fvg = has_fvg;
   out.thesis.ob = has_ob;

   RejectionEvidence rej;
   RejectionEngine_Clear(rej);
   if(has_fvg)
     {
      RejectionEngine_MeasureAtZone(veh.direction, fvg.lower, fvg.upper, atr, rej);
      rej.zone_source = "FVG";
     }
   if(!rej.detected && has_ob)
     {
      RejectionEngine_MeasureAtZone(veh.direction, ob.lower, ob.upper, atr, rej);
      rej.zone_source = "OB";
     }
   out.thesis.rejection = rej.detected;
   out.thesis.displacement = (veh.displacement >= 12);

   if(veh.strategy == ENTRY_SWEEP)
     {
      out.thesis.liquidity_source = "SWEEP";
      out.thesis.entry_reason = "liquidity_sweep_reclaim";
     }
   else if(veh.strategy == ENTRY_BOS)
     {
      out.thesis.liquidity_source = "STRUCTURE";
      out.thesis.entry_reason = "break_of_structure";
     }
   else
     {
      out.thesis.liquidity_source = "NONE";
      out.thesis.entry_reason = out.thesis.strategy;
     }

   out.thesis.why_market = "regime=" + EnumToString(g_struct.state) + " htf=" + out.thesis.htf_context;
   out.thesis.why_direction = ThesisCoordinator_Dir(veh.direction) + " vehicle=" + out.thesis.strategy;
   out.thesis.why_level = out.thesis.zone;
   out.thesis.why_now = "closed_bar_confirmation";
   out.thesis.what_invalidates = "beyond_initial_SL_or_thesis_flip";
   out.thesis.completeness = "COMPLETE";
   out.thesis.setup_created_time = TimeCurrent();
   // Progression label from evidence (not a hard gate by itself)
   string prog = "LIQUIDITY_EVENT";
   if(out.thesis.vehicle_structural) prog = "STRUCTURE_CONFIRMED";
   if(out.thesis.displacement) prog = "DISPLACEMENT_CONFIRMED";
   if(has_fvg || has_ob) prog = "ZONE_FORMED";
   if(out.thesis.rejection) prog = "REJECTION_DETECTED";
   out.thesis.progression_state = prog;
   out.thesis.geometry_valid = false; // set later at current-price validation
   out.thesis.ready_for_gates = true;  // vehicle assembled; geometry checked downstream
   out.ready = true;

   Print("[V20][THESIS] ASSEMBLED | strategy=", out.thesis.strategy,
         " | dir=", ThesisCoordinator_Dir(veh.direction),
         " | event_id=", veh.event_id,
         " | fvg=", (has_fvg ? "Y" : "N"),
         " | ob=", (has_ob ? "Y" : "N"),
         " | zone=", out.thesis.zone,
         " | rejection=", (rej.detected ? "Y" : "N"),
         " | displacement=", (out.thesis.displacement ? "Y" : "N"),
         " | htf=", out.thesis.htf_context,
         " | score=", veh.final_score,
         " | WHY_MARKET=", out.thesis.why_market,
         " | WHY_DIR=", out.thesis.why_direction,
         " | WHY_LEVEL=", out.thesis.why_level,
         " | WHY_NOW=", out.thesis.why_now,
         " | INVALIDATION=", out.thesis.what_invalidates,
         " | progression=", out.thesis.progression_state);
   return true;
  }

// Phase 5E: current-price geometry — does NOT move SL
// Returns true if SL is on the protective side of live trigger.
bool ThesisCoordinator_ValidateGeometry(const int direction,
                                        const double trigger_price,
                                        const double candidate_sl,
                                        const double anchor_price,
                                        const string anchor_source,
                                        const int age_bars,
                                        TradeThesis &thesis)
  {
   thesis.geometry_valid = false;
   thesis.geometry_reason = "";
   if(direction == SIGNAL_BUY)
     {
      if(candidate_sl >= trigger_price)
        {
         thesis.geometry_reason = "STALE_SETUP_GEOMETRY";
         thesis.progression_state = "REJECTED";
         thesis.ready_for_gates = false;
         Print("[V20][THESIS][GEOMETRY] INVALID | reason=STALE_SETUP_GEOMETRY",
               " | dir=BUY | sl=", DoubleToString(candidate_sl, _Digits),
               " | trigger=", DoubleToString(trigger_price, _Digits),
               " | anchor=", DoubleToString(anchor_price, _Digits),
               " | source=", anchor_source,
               " | age_bars=", age_bars);
         return false;
        }
     }
   else if(direction == SIGNAL_SELL)
     {
      if(candidate_sl <= trigger_price)
        {
         thesis.geometry_reason = "STALE_SETUP_GEOMETRY";
         thesis.progression_state = "REJECTED";
         thesis.ready_for_gates = false;
         Print("[V20][THESIS][GEOMETRY] INVALID | reason=STALE_SETUP_GEOMETRY",
               " | dir=SELL | sl=", DoubleToString(candidate_sl, _Digits),
               " | trigger=", DoubleToString(trigger_price, _Digits),
               " | anchor=", DoubleToString(anchor_price, _Digits),
               " | source=", anchor_source,
               " | age_bars=", age_bars);
         return false;
        }
     }
   thesis.geometry_valid = true;
   thesis.geometry_reason = "OK";
   thesis.progression_state = "GEOMETRY_VALIDATED";
   thesis.setup_age_bars = age_bars;
   return true;
  }

#endif // V20_THESIS_COORDINATOR_MQH

