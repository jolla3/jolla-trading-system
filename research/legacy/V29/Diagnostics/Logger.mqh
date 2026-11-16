//+------------------------------------------------------------------+
//| Logger.mqh                                                           |
//| Master Spec Sec 69 (category tags) and Sec 70 (no silent failure).  |
//|                                                                       |
//| Most modules print directly with the [V20][CATEGORY] tag inline      |
//| at the point of the event, which is clearer in context than routing |
//| through an indirection layer. This module exists specifically for   |
//| the "no silent failure" contract (Sec 70): every failure that       |
//| affects trading must report function, symbol, operation, retcode/   |
//| error, reason, and relevant values - Log_Failure() enforces that    |
//| shape so a failure can never be logged as a bare "return false".    |
//+------------------------------------------------------------------+
#ifndef V20_LOGGER_MQH
#define V20_LOGGER_MQH

void Log_Failure(const string function_name, const string symbol, const string operation,
                  const int error_or_retcode, const string reason, const string relevant_values = "")
  {
   Print("[V20][ERROR] Function=", function_name,
         " | Symbol=", symbol,
         " | Operation=", operation,
         " | Error/Retcode=", error_or_retcode,
         " | Reason=", reason,
         (relevant_values == "" ? "" : (" | " + relevant_values)));
  }

void Log_Category(const string category, const string message)
  {
   Print("[V20][", category, "] ", message);
  }

#endif // V20_LOGGER_MQH
