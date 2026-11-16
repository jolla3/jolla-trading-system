//+------------------------------------------------------------------+
//| ErrorTaxonomy.mqh — Phase 5C                                       |
//| Separate DATA / CONFIG / BROKER / EXECUTION / STRATEGY / RISK /    |
//| POSITION MANAGEMENT. Never report a data failure as a strategy     |
//| rejection, or a normal strategy rejection as an error.             |
//+------------------------------------------------------------------+
#ifndef V20_ERROR_TAXONOMY_MQH
#define V20_ERROR_TAXONOMY_MQH

#include "V20Enums.mqh"

string ErrorTaxonomy_ClassName(const ENUM_ERROR_CLASS c)
  {
   switch(c)
     {
      case ERR_CLASS_DATA:       return "DATA_ERROR";
      case ERR_CLASS_CONFIG:     return "CONFIG_ERROR";
      case ERR_CLASS_BROKER:     return "BROKER_ERROR";
      case ERR_CLASS_EXECUTION:  return "EXECUTION_ERROR";
      case ERR_CLASS_STRATEGY:   return "STRATEGY_REJECTION";
      case ERR_CLASS_RISK:       return "RISK_REJECTION";
      case ERR_CLASS_POS_MGMT:   return "POSITION_MANAGEMENT_STATE";
      default:                   return "UNKNOWN";
     }
  }

void ErrorTaxonomy_Log(const ENUM_ERROR_CLASS cls, const string tag,
                       const string reason, const string values = "")
  {
   Print("[V20][", tag, "]",
         " | class=", ErrorTaxonomy_ClassName(cls),
         " | reason=", reason,
         (values == "" ? "" : (" | " + values)));
  }

#endif // V20_ERROR_TAXONOMY_MQH
