//+------------------------------------------------------------------+
//| PositionLifecycle.mqh — Phase 5C                                   |
//| Explains why the position is currently alive.                      |
//| Does not change risk parameters.                                   |
//+------------------------------------------------------------------+
#ifndef V20_POSITION_LIFECYCLE_MQH
#define V20_POSITION_LIFECYCLE_MQH

#include "../Core/V20Enums.mqh"
#include "../Core/V20Types.mqh"

string PositionLifecycle_StageName(const ENUM_POSITION_STAGE st)
  {
   switch(st)
     {
      case POS_FLAT:               return "FLAT";
      case POS_ENTERED:            return "ENTERED";
      case POS_INITIAL_PROTECTION: return "INITIAL_PROTECTION";
      case POS_EARLY_DEVELOPMENT:  return "EARLY_DEVELOPMENT";
      case POS_PROGRESSING:        return "PROGRESSING";
      case POS_THESIS_CONFIRMING:  return "THESIS_CONFIRMING";
      case POS_PROTECTED:          return "PROTECTED";
      case POS_MATURE:             return "MATURE";
      case POS_ADVERSE:            return "ADVERSE";
      case POS_THESIS_INVALIDATED: return "THESIS_INVALIDATED";
      case POS_EXITING:            return "EXITING";
      default:                     return "UNKNOWN";
     }
  }

string PositionLifecycle_TrailClassName(const ENUM_TRAIL_CLASS c)
  {
   switch(c)
     {
      case TRAIL_NOT_ELIGIBLE:            return "TRAIL_NOT_ELIGIBLE";
      case TRAIL_ELIGIBLE_BUT_BLOCKED:    return "TRAIL_ELIGIBLE_BUT_BLOCKED";
      case TRAIL_CANDIDATE_NOT_IMPROVING: return "TRAIL_CANDIDATE_NOT_IMPROVING";
      case TRAIL_MODIFICATION_FAILED:     return "TRAIL_MODIFICATION_FAILED";
      case TRAIL_MODIFIED:                return "TRAIL_MODIFIED";
      default:                            return "TRAIL_CLASS_NONE";
     }
  }

ENUM_POSITION_STAGE PositionLifecycle_Classify(const PositionState &p, const double r_now)
  {
   if(!p.is_open) return POS_FLAT;
   if(p.thesis_lifecycle == THESIS_INVALIDATED || p.thesis_state == 2)
      return POS_THESIS_INVALIDATED;
   int age = (p.open_time > 0) ? (int)(TimeCurrent() - p.open_time) : 0;
   if(age <= 2) return POS_ENTERED;
   if(r_now < 0.0) return POS_ADVERSE;
   if(p.breakeven_done && r_now >= 1.0) return POS_MATURE;
   if(p.breakeven_done) return POS_PROTECTED;
   if(p.post_entry_confirmed) return POS_THESIS_CONFIRMING;
   if(r_now >= 0.35) return POS_PROGRESSING;
   if(r_now > 0.0) return POS_EARLY_DEVELOPMENT;
   return POS_INITIAL_PROTECTION;
  }

ENUM_TRAIL_CLASS PositionLifecycle_TrailClass(const bool activation_ready,
                                              const bool have_candidate,
                                              const bool improves,
                                              const bool modify_failed,
                                              const string block_reason)
  {
   if(modify_failed) return TRAIL_MODIFICATION_FAILED;
   if(!activation_ready) return TRAIL_NOT_ELIGIBLE;
   if(have_candidate && improves) return TRAIL_MODIFIED; // caller sets after success
   if(block_reason == "NO_IMPROVEMENT" || block_reason == "STRUCTURAL_NO_IMPROVEMENT")
      return TRAIL_CANDIDATE_NOT_IMPROVING;
   if(activation_ready && (block_reason == "WAITING_POST_ENTRY_STRUCTURE" ||
                           block_reason == "ANCHOR_IS_ENTRY_EST" ||
                           block_reason == "NO_VALID_ANCHOR" ||
                           block_reason == "ADVERSE_NO_STRUCTURAL"))
      return TRAIL_ELIGIBLE_BUT_BLOCKED;
   if(!have_candidate) return TRAIL_ELIGIBLE_BUT_BLOCKED;
   return TRAIL_CANDIDATE_NOT_IMPROVING;
  }

#endif // V20_POSITION_LIFECYCLE_MQH
