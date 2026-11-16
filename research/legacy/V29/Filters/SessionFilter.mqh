//+------------------------------------------------------------------+
//| SessionFilter.mqh - multi-window session permission ONLY           |
//| Answers: is trading permitted now? Never creates trades.           |
//| Broker server time (TimeCurrent()). End hour exclusive.            |
//+------------------------------------------------------------------+
#ifndef V20_SESSION_FILTER_MQH
#define V20_SESSION_FILTER_MQH

#include "../Config/V20Config.mqh"

bool SessionFilter_InWindow(const int start_h, const int end_h, const int now_mins)
  {
   if(start_h == end_h) return false; // disabled / zero-length
   int start_mins = start_h * 60;
   int end_mins   = end_h * 60;
   if(start_mins < end_mins)
      return (now_mins >= start_mins && now_mins < end_mins);
   // overnight wrap e.g. 22:00-06:00
   return (now_mins >= start_mins || now_mins < end_mins);
  }

bool SessionFilter_OK()
  {
   if(!InpSessionEnabled) return true;

   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   int now_mins = dt.hour * 60 + dt.min;

   bool in1 = SessionFilter_InWindow(InpSessionStartHour, InpSessionEndHour, now_mins);
   bool in2 = InpSession2Enabled && SessionFilter_InWindow(InpSession2StartHour, InpSession2EndHour, now_mins);
   bool in3 = InpSession3Enabled && SessionFilter_InWindow(InpSession3StartHour, InpSession3EndHour, now_mins);
   bool allowed = in1 || in2 || in3;

   static datetime last_print = 0;
   if(!allowed && (int)(TimeCurrent() - last_print) > 300)
     {
      string active = "";
      if(in1) active += "PRIMARY ";
      if(in2) active += "SESSION2 ";
      if(in3) active += "SESSION3 ";
      if(active == "") active = "NONE";
      Print("[V20][SESSION CHECK] server_time=", dt.hour, ":", (dt.min < 10 ? "0" : ""), dt.min,
            " | primary=", InpSessionStartHour, ":00-", InpSessionEndHour, ":00",
            " | s2=", (InpSession2Enabled ? "on" : "off"), " ", InpSession2StartHour, "-", InpSession2EndHour,
            " | s3=", (InpSession3Enabled ? "on" : "off"), " ", InpSession3StartHour, "-", InpSession3EndHour,
            " | session_allowed=false | active=", active);
      last_print = TimeCurrent();
     }
   else if(allowed)
     {
      static datetime last_ok = 0;
      if((int)(TimeCurrent() - last_ok) > 3600)
        {
         string name = in1 ? "PRIMARY" : (in2 ? "SESSION2" : "SESSION3");
         Print("[V20][SESSION CHECK] server_time=", dt.hour, ":", (dt.min < 10 ? "0" : ""), dt.min,
               " | session=", name, " | session_allowed=true");
         last_ok = TimeCurrent();
        }
     }
   return allowed;
  }

#endif
