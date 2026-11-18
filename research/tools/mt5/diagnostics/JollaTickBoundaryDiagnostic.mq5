#property strict
#property script_show_inputs
#property version   "1.00"
#property description "Read-only HFM XAUUSD tick-boundary comparison; no file or trading APIs."

input string InpSymbol                  = "XAUUSD";
input string InpExpectedServer          = "HFMarketsKE-Live2";
input ulong  InpCursorTimeMsc           = 1794873072838;
input uint   InpCopyTicksSampleCount    = 128;
input uint   InpRangeBeforeMilliseconds = 1000;
input uint   InpRangeAfterMilliseconds  = 5000;
input string InpExpectedCursorSignature = "3855.8600000000|3856.2700000000|0.0000000000|0|0.0000000000|1794873072838|1030";

string TickSignature(const MqlTick &tick)
{
   return StringFormat("%s|%s|%s|%I64u|%s|%I64u|%u",
      DoubleToString(tick.bid,10),DoubleToString(tick.ask,10),
      DoubleToString(tick.last,10),(ulong)tick.volume,
      DoubleToString(tick.volume_real,10),(ulong)tick.time_msc,(uint)tick.flags);
}

string TickTimeText(const ulong time_msc)
{
   datetime seconds=(datetime)(time_msc/1000);
   return StringFormat("%s.%03I64u",
      TimeToString(seconds,TIME_DATE|TIME_SECONDS),time_msc%1000);
}

void PrintTickResults(const string method,MqlTick &ticks[],const int copied,
                      const int api_error,const bool connected_before,
                      const bool connected_after,const ulong elapsed_us,
                      const bool count_bounded)
{
   int available=ArraySize(ticks);
   int inspect_count=(copied>0?copied:0);
   if(inspect_count>available)
      inspect_count=available;

   string first_time="none";
   string last_time="none";
   string first_signature="none";
   string last_signature="none";
   int expected_signature_count=0;

   if(inspect_count>0)
   {
      first_time=TickTimeText(ticks[0].time_msc);
      last_time=TickTimeText(ticks[inspect_count-1].time_msc);
      first_signature=TickSignature(ticks[0]);
      last_signature=TickSignature(ticks[inspect_count-1]);
   }

   for(int i=0;i<inspect_count;i++)
      if(TickSignature(ticks[i])==InpExpectedCursorSignature)
         expected_signature_count++;

   PrintFormat("BOUNDARY_DIAGNOSTIC_RESULT method=%s connected_before=%s connected_after=%s returned_count=%d array_size=%d api_error=%d elapsed_us=%I64u sample_count_bounded=%s sample_limit=%u first_time=%s last_time=%s expected_cursor_signature_count=%d",
      method,connected_before?"true":"false",connected_after?"true":"false",
      copied,available,api_error,elapsed_us,count_bounded?"true":"false",
      InpCopyTicksSampleCount,first_time,last_time,expected_signature_count);
   PrintFormat("BOUNDARY_DIAGNOSTIC_EDGE method=%s first_signature=%s last_signature=%s expected_signature=%s",
      method,first_signature,last_signature,InpExpectedCursorSignature);

   for(int i=0;i<inspect_count;i++)
      PrintFormat("BOUNDARY_DIAGNOSTIC_TICK method=%s index=%d time=%s time_msc=%I64u signature=%s",
         method,i,TickTimeText(ticks[i].time_msc),ticks[i].time_msc,
         TickSignature(ticks[i]));
}

void OnStart()
{
   if(InpSymbol!="XAUUSD")
   {
      PrintFormat("BOUNDARY_DIAGNOSTIC_ABORT reason=unexpected_symbol symbol=%s",InpSymbol);
      return;
   }
   if(InpExpectedServer=="" || InpCursorTimeMsc==0 ||
      InpCopyTicksSampleCount==0 || InpCopyTicksSampleCount>512 ||
      InpRangeBeforeMilliseconds>30000 || InpRangeAfterMilliseconds>30000 ||
      InpExpectedCursorSignature=="")
   {
      Print("BOUNDARY_DIAGNOSTIC_ABORT reason=invalid_input");
      return;
   }
   if(InpCursorTimeMsc<InpRangeBeforeMilliseconds ||
      InpCursorTimeMsc>4102444800000-(ulong)InpRangeAfterMilliseconds)
   {
      Print("BOUNDARY_DIAGNOSTIC_ABORT reason=cursor_range_overflow");
      return;
   }

   string server=AccountInfoString(ACCOUNT_SERVER);
   string company=AccountInfoString(ACCOUNT_COMPANY);
   string company_upper=company;
   StringToUpper(company_upper);
   StringReplace(company_upper," ","");
   StringReplace(company_upper,"-","");
   StringReplace(company_upper,"_","");
   ENUM_ACCOUNT_TRADE_MODE account_mode=
      (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);

   PrintFormat("BOUNDARY_DIAGNOSTIC_CONTEXT symbol=%s server=%s company=%s account_mode=%d terminal_connected=%s symbol_exists=%s symbol_selected=%s",
      InpSymbol,server,company,(int)account_mode,
      (bool)TerminalInfoInteger(TERMINAL_CONNECTED)?"true":"false",
      (bool)SymbolInfoInteger(InpSymbol,SYMBOL_EXIST)?"true":"false",
      (bool)SymbolInfoInteger(InpSymbol,SYMBOL_SELECT)?"true":"false");

   if(server!=InpExpectedServer || StringFind(company_upper,"HFM")<0 ||
      account_mode!=ACCOUNT_TRADE_MODE_REAL)
   {
      PrintFormat("BOUNDARY_DIAGNOSTIC_ABORT reason=account_scope_mismatch expected_server=%s actual_server=%s",
         InpExpectedServer,server);
      return;
   }
   if(!SymbolInfoInteger(InpSymbol,SYMBOL_EXIST) ||
      !SymbolInfoInteger(InpSymbol,SYMBOL_SELECT))
   {
      Print("BOUNDARY_DIAGNOSTIC_ABORT reason=symbol_missing_or_not_selected; no Market Watch changes were made");
      return;
   }

   ulong range_from=InpCursorTimeMsc-(ulong)InpRangeBeforeMilliseconds;
   ulong range_to=InpCursorTimeMsc+(ulong)InpRangeAfterMilliseconds;
   PrintFormat("BOUNDARY_DIAGNOSTIC_REQUEST cursor_time_msc=%I64u expected_signature=%s CopyTicks_from=%I64u CopyTicks_count=%u CopyTicksRange_from=%I64u CopyTicksRange_to=%I64u",
      InpCursorTimeMsc,InpExpectedCursorSignature,InpCursorTimeMsc,
      InpCopyTicksSampleCount,range_from,range_to);

   // Query A: same cursor and bounded row count. No collector cursor is shared.
   MqlTick tail_ticks[];
   bool tail_connected_before=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   ResetLastError();
   ulong tail_started_us=GetMicrosecondCount();
   int tail_copied=CopyTicks(InpSymbol,tail_ticks,COPY_TICKS_ALL,
                             InpCursorTimeMsc,InpCopyTicksSampleCount);
   ulong tail_elapsed_us=GetMicrosecondCount()-tail_started_us;
   int tail_error=GetLastError();
   bool tail_connected_after=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   PrintTickResults("CopyTicks",tail_ticks,tail_copied,tail_error,
                    tail_connected_before,tail_connected_after,
                    tail_elapsed_us,true);

   // Query B: short inclusive range around the exact archived cursor.
   MqlTick range_ticks[];
   bool range_connected_before=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   ResetLastError();
   ulong range_started_us=GetMicrosecondCount();
   int range_copied=CopyTicksRange(InpSymbol,range_ticks,COPY_TICKS_ALL,
                                   range_from,range_to);
   ulong range_elapsed_us=GetMicrosecondCount()-range_started_us;
   int range_error=GetLastError();
   bool range_connected_after=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   PrintFormat("BOUNDARY_DIAGNOSTIC_RANGE_BOUNDS from_msc=%I64u to_msc=%I64u inclusive=true",
      range_from,range_to);
   PrintTickResults("CopyTicksRange",range_ticks,range_copied,range_error,
                    range_connected_before,range_connected_after,
                    range_elapsed_us,false);

   Print("BOUNDARY_DIAGNOSTIC_COMPLETE files_written=0 collector_cursor_mutated=false trading_api_used=false");
}
