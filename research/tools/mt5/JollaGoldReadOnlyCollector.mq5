#property strict
#property version   "1.05"
#property description "Jolla HFM Gold Research Collector - READ ONLY. No trade or position APIs."

input string InpSymbols                   = "XAUUSD,XAUUSD247";
input int    InpTimerMilliseconds          = 500;
input int    InpInitialTickLookbackMinutes= 15;
input int    InpMaxTicksPerPoll            = 20000;
input int    InpBarRecoveryCount           = 500;
input int    InpBarRetrySeconds            = 5;
input int    InpClockSampleSeconds         = 5;
input bool   InpRequireHFMCompany          = true;

struct SymbolState
{
   string symbol;
   bool   cursor_initialized;
   bool   cursor_stalled;
   long   last_tick_msc;
   int    last_tick_msc_occurrences;
   long   tick_sequence;
   long   batch_sequence;
   string spec_fingerprint;
   string last_tick_signature;
};

struct BarState
{
   string          symbol;
   ENUM_TIMEFRAMES timeframe;
   datetime        current_bar_open;
   datetime        last_completed_bar_open;
   bool            initialized;
   bool            history_ready;
   uint            last_history_attempt_ms;
   string          forming_signature;
};

SymbolState g_symbols[];
BarState    g_bars[];
ENUM_TIMEFRAMES g_timeframes[5]={PERIOD_M1,PERIOD_M5,PERIOD_M15,PERIOD_H1,PERIOD_H4};

string g_root_dir="";
string g_run_id="";
string g_server="";
string g_company="";
string g_account_mode="";
string g_account_currency="";
int    g_poll_count=0;
uint   g_last_timer_ms=0;
datetime g_last_clock_sample=0;
bool   g_initialized=false;
bool   g_connection_state_initialized=false;
bool   g_last_terminal_connected=false;

// -----------------------------------------------------------------------------
// Small string/time/file helpers
// -----------------------------------------------------------------------------
string SafeName(string value)
{
   StringReplace(value,"\\","_");
   StringReplace(value,"/","_");
   StringReplace(value,":","_");
   StringReplace(value," ","_");
   StringReplace(value,".","_");
   StringReplace(value,"#","_");
   StringReplace(value,"?","_");
   StringReplace(value,"*","_");
   return value;
}

string DateKey(datetime value)
{
   string s=TimeToString(value,TIME_DATE);
   StringReplace(s,".","");
   return s;
}

string HourKey(datetime value)
{
   MqlDateTime dt;
   TimeToStruct(value,dt);
   return StringFormat("%02d",dt.hour);
}

string ServerDateTime(datetime value)
{
   return TimeToString(value,TIME_DATE|TIME_SECONDS);
}

string TickSignature(const MqlTick &tick)
{
   return StringFormat("%s|%s|%s|%I64u|%s|%I64u|%u",
      DoubleToString(tick.bid,10),DoubleToString(tick.ask,10),
      DoubleToString(tick.last,10),(ulong)tick.volume,
      DoubleToString(tick.volume_real,10),(ulong)tick.time_msc,(uint)tick.flags);
}

string AccountModeName()
{
   ENUM_ACCOUNT_TRADE_MODE mode=(ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(mode==ACCOUNT_TRADE_MODE_DEMO) return "DEMO";
   if(mode==ACCOUNT_TRADE_MODE_REAL) return "LIVE";
   if(mode==ACCOUNT_TRADE_MODE_CONTEST) return "CONTEST";
   return "UNKNOWN";
}

int OpenAppendCsv(const string relative_path)
{
   // Use explicit UTF-8 so the Python ingestor can read collector output without guessing encoding.
   int flags=FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ;
   int handle=FileOpen(relative_path,flags,StringGetCharacter(",",0),CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("COLLECTOR_FILE_OPEN_ERROR path=%s error=%d",relative_path,GetLastError());
      return INVALID_HANDLE;
   }
   FileSeek(handle,0,SEEK_END);
   return handle;
}

bool IsNewFile(const int handle)
{
   // Treat an empty file or an encoding-only BOM as new (UTF-8: 3 bytes; UTF-16: 2 bytes).
   return (FileSize(handle)<=3);
}

void AppendEventRow(const string code,const string symbol,const string detail,
                    const long batch_sequence,const long interval_start_msc,
                    const long interval_end_msc)
{
   string path=g_root_dir+"\\events.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;
   if(IsNewFile(h))
      FileWrite(h,"capture_server_time_calculated","last_quote_server_time",
                  "capture_gmt_time","capture_local_time","calculated_server_minus_gmt_seconds",
                  "last_quote_lag_ms","clock_quality","poll_sequence","code","symbol","detail",
                  "run_id","batch_sequence","interval_start_msc","interval_end_msc");
   datetime server_calculated=TimeTradeServer();
   datetime last_quote_server=TimeCurrent();
   datetime capture_gmt=TimeGMT();
   datetime capture_local=TimeLocal();
   long offset_calculated=(long)server_calculated-(long)capture_gmt;
   long quote_lag_ms=((long)server_calculated-(long)last_quote_server)*1000;
   string clock_quality=(MathAbs(quote_lag_ms)<=5000?"fresh_quote_crosscheck":"calculated_only");
   FileWrite(h,ServerDateTime(server_calculated),ServerDateTime(last_quote_server),
             ServerDateTime(capture_gmt),ServerDateTime(capture_local),offset_calculated,
             quote_lag_ms,clock_quality,(long)g_poll_count,code,symbol,detail,
             g_run_id,batch_sequence,interval_start_msc,interval_end_msc);
   FileFlush(h);
   FileClose(h);
   PrintFormat("COLLECTOR_EVENT code=%s symbol=%s detail=%s",code,symbol,detail);
}

void AppendEvent(const string code,const string symbol,const string detail)
{
   AppendEventRow(code,symbol,detail,0,0,0);
}

void AppendBatchEvent(const string code,const string symbol,const string detail,
                      const long batch_sequence,const long interval_start_msc,
                      const long interval_end_msc)
{
   AppendEventRow(code,symbol,detail,batch_sequence,interval_start_msc,interval_end_msc);
}

void AppendTickPollMetric(const string symbol,const ulong requested_from_msc,
                          const int requested_count,const bool cursor_initialized_before,
                          const long cursor_msc_before,const int cursor_occurrences_before,
                          const datetime call_started_server,const datetime call_finished_server,
                          const datetime call_started_gmt,const datetime call_finished_gmt,
                          const ulong call_started_us,const ulong call_finished_us,
                          const int returned_count,const int copy_error,const int batch_sequence,
                          const string api_status,const string boundary_status,
                          const bool batch_capped,const long cursor_msc_after,
                          const int cursor_occurrences_after,const int rows_persisted,
                          const string outcome)
{
   string path=g_root_dir+"\\tick_poll_metrics.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;
   if(IsNewFile(h))
   {
      uint header_bytes=FileWrite(h,"run_id","poll_sequence","symbol","batch_sequence",
          "requested_from_msc","requested_count","cursor_initialized_before",
          "cursor_msc_before","cursor_occurrences_before",
          "call_started_server_time_calculated","call_finished_server_time_calculated",
          "call_started_gmt_time","call_finished_gmt_time",
          "started_monotonic_us","finished_monotonic_us","duration_us",
          "returned_count","copy_error","api_status","boundary_status","batch_capped",
          "cursor_msc_after","cursor_occurrences_after","rows_persisted","outcome");
      if(header_bytes==0)
      {
         FileClose(h);
         AppendEvent("TICK_POLL_METRIC_HEADER_FAILED",symbol,"Cannot write tick_poll_metrics.csv header");
         return;
      }
   }
   long duration_us=(long)(call_finished_us-call_started_us);
   uint row_bytes=FileWrite(h,g_run_id,(long)g_poll_count,symbol,batch_sequence,
       (long)requested_from_msc,requested_count,cursor_initialized_before,
       cursor_msc_before,cursor_occurrences_before,
       ServerDateTime(call_started_server),ServerDateTime(call_finished_server),
       ServerDateTime(call_started_gmt),ServerDateTime(call_finished_gmt),
       (long)call_started_us,(long)call_finished_us,duration_us,
       returned_count,copy_error,api_status,boundary_status,batch_capped,
       cursor_msc_after,cursor_occurrences_after,rows_persisted,outcome);
   FileFlush(h);
   FileClose(h);
   if(row_bytes==0)
      PrintFormat("COLLECTOR_METRIC_WRITE_FAILED symbol=%s poll=%d",symbol,g_poll_count);
}

void AppendManifest(const string key,const string value)
{
   string path=g_root_dir+"\\manifest.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;
   if(IsNewFile(h))
      FileWrite(h,"field","value");
   FileWrite(h,key,value);
   FileFlush(h);
   FileClose(h);
}

void WriteClockSample()
{
   datetime last_quote_server=TimeCurrent();
   datetime server_calculated=TimeTradeServer();
   datetime gmt_time=TimeGMT();
   datetime local_time=TimeLocal();
   long calculated_offset=(long)server_calculated-(long)gmt_time;
   long quote_lag_ms=((long)server_calculated-(long)last_quote_server)*1000;
   string clock_quality=(MathAbs(quote_lag_ms)<=5000?"fresh_quote_crosscheck":"calculated_only");

   string path=g_root_dir+"\\clock_samples.csv";
   int h=OpenAppendCsv(path);
   if(h!=INVALID_HANDLE)
   {
      if(IsNewFile(h))
         FileWrite(h,"poll_sequence","server_time_calculated","last_quote_server_time",
                      "gmt_time","local_time","calculated_server_minus_gmt_seconds",
                      "last_quote_lag_ms","clock_quality",
                      "terminal_connected","terminal_trade_allowed");
      FileWrite(h,(long)g_poll_count,ServerDateTime(server_calculated),
                ServerDateTime(last_quote_server),ServerDateTime(gmt_time),
                ServerDateTime(local_time),calculated_offset,quote_lag_ms,clock_quality,
                (bool)TerminalInfoInteger(TERMINAL_CONNECTED),
                (bool)TerminalInfoInteger(TERMINAL_TRADE_ALLOWED));
      FileFlush(h);
      FileClose(h);
   }
   g_last_clock_sample=local_time;
}

string Sha256Text(const string value)
{
   uchar data[];
   uchar key[];
   uchar digest[];
   int copied=StringToCharArray(value,data,0,StringLen(value),CP_UTF8);
   if(copied<=0) return "";
   int bytes=CryptEncode(CRYPT_HASH_SHA256,data,key,digest);
   if(bytes!=32 || ArraySize(digest)!=32) return "";
   string hex="";
   for(int i=0;i<32;i++)
      hex+=StringFormat("%02X",(int)digest[i]);
   return hex;
}

string BuildSpecFingerprint(const string symbol)
{
   string s=symbol;
   s+="|"+SymbolInfoString(symbol,SYMBOL_DESCRIPTION);
   s+="|"+SymbolInfoString(symbol,SYMBOL_PATH);
   s+="|"+SymbolInfoString(symbol,SYMBOL_CURRENCY_BASE);
   s+="|"+SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT);
   s+="|"+SymbolInfoString(symbol,SYMBOL_CURRENCY_MARGIN);
   s+="|digits="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_DIGITS));
   s+="|point="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_POINT),10);
   s+="|contract="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE),10);
   s+="|tick_size="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE),10);
   s+="|volume_min="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN),8);
   s+="|volume_max="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX),8);
   s+="|volume_step="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP),8);
   s+="|volume_limit="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_LIMIT),8);
   s+="|calc_mode="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_TRADE_CALC_MODE));
   s+="|trade_mode="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE));
   s+="|execution="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE));
   s+="|filling="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE));
   s+="|order_modes="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_ORDER_MODE));
   s+="|expiration_modes="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_EXPIRATION_MODE));
   s+="|stops="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL));
   s+="|freeze="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_TRADE_FREEZE_LEVEL));
   s+="|swap_mode="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_SWAP_MODE));
   s+="|swap_long="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_SWAP_LONG),10);
   s+="|swap_short="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_SWAP_SHORT),10);
   s+="|swap_rollover3days="+IntegerToString((int)SymbolInfoInteger(symbol,SYMBOL_SWAP_ROLLOVER3DAYS));
   s+="|margin_initial="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_MARGIN_INITIAL),10);
   s+="|margin_maintenance="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_MARGIN_MAINTENANCE),10);
   s+="|margin_hedged="+DoubleToString(SymbolInfoDouble(symbol,SYMBOL_MARGIN_HEDGED),10);
   return Sha256Text(s);
}

void WriteSymbolSpecification(const string symbol,const string reason)
{
   string path=g_root_dir+"\\symbols.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;

   if(IsNewFile(h))
      FileWrite(h,"observed_server_time_calculated","last_quote_server_time","reason","symbol","description","path",
                   "base_currency","profit_currency","margin_currency",
                   "digits","point","contract_size","tick_size","tick_value",
                   "tick_value_profit","tick_value_loss","volume_min","volume_max",
                   "volume_step","volume_limit","trade_calc_mode","trade_mode",
                   "execution_mode","filling_mode_flags","order_mode_flags",
                   "stops_level_points","freeze_level_points","swap_mode",
                   "swap_long","swap_short","bid","ask","quote_time_server",
                   "has_tick","spec_fingerprint");

   MqlTick tick;
   bool has_tick=SymbolInfoTick(symbol,tick);
   FileWrite(h,ServerDateTime(TimeTradeServer()),ServerDateTime(TimeCurrent()),reason,symbol,
             SymbolInfoString(symbol,SYMBOL_DESCRIPTION),
             SymbolInfoString(symbol,SYMBOL_PATH),
             SymbolInfoString(symbol,SYMBOL_CURRENCY_BASE),
             SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT),
             SymbolInfoString(symbol,SYMBOL_CURRENCY_MARGIN),
             (long)SymbolInfoInteger(symbol,SYMBOL_DIGITS),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_POINT),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_PROFIT),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_LOSS),10),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN),8),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX),8),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP),8),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_VOLUME_LIMIT),8),
             EnumToString((ENUM_SYMBOL_CALC_MODE)SymbolInfoInteger(symbol,SYMBOL_TRADE_CALC_MODE)),
             EnumToString((ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE)),
             EnumToString((ENUM_SYMBOL_TRADE_EXECUTION)SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE)),
             (long)SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE),
             (long)SymbolInfoInteger(symbol,SYMBOL_ORDER_MODE),
             (long)SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL),
             (long)SymbolInfoInteger(symbol,SYMBOL_TRADE_FREEZE_LEVEL),
             EnumToString((ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(symbol,SYMBOL_SWAP_MODE)),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_SWAP_LONG),8),
             DoubleToString(SymbolInfoDouble(symbol,SYMBOL_SWAP_SHORT),8),
             has_tick?DoubleToString(tick.bid,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             has_tick?DoubleToString(tick.ask,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             has_tick?ServerDateTime(tick.time):"",
             has_tick,
             BuildSpecFingerprint(symbol));
   FileFlush(h);
   FileClose(h);
}

void WriteSessions(const string symbol)
{
   string path=g_root_dir+"\\sessions.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;
   if(IsNewFile(h))
      FileWrite(h,"symbol","session_type","day","session_index",
                   "from_seconds_after_midnight","to_seconds_after_midnight",
                   "from_hhmm","to_hhmm");
   for(int day=0;day<7;day++)
   {
      for(uint idx=0;idx<16;idx++)
      {
         datetime from_time=0,to_time=0;
         if(SymbolInfoSessionQuote(symbol,(ENUM_DAY_OF_WEEK)day,idx,from_time,to_time))
            FileWrite(h,symbol,"QUOTE",EnumToString((ENUM_DAY_OF_WEEK)day),(long)idx,
                      (long)from_time,(long)to_time,
                      TimeToString(from_time,TIME_MINUTES),
                      TimeToString(to_time,TIME_MINUTES));
         else
            break;
      }
      for(uint idx=0;idx<16;idx++)
      {
         datetime from_time=0,to_time=0;
         if(SymbolInfoSessionTrade(symbol,(ENUM_DAY_OF_WEEK)day,idx,from_time,to_time))
            FileWrite(h,symbol,"TRADE",EnumToString((ENUM_DAY_OF_WEEK)day),(long)idx,
                      (long)from_time,(long)to_time,
                      TimeToString(from_time,TIME_MINUTES),
                      TimeToString(to_time,TIME_MINUTES));
         else
            break;
      }
   }
   FileFlush(h);
   FileClose(h);
}

void WriteQuoteSnapshot(const int index)
{
   string symbol=g_symbols[index].symbol;
   MqlTick tick;
   bool ok=SymbolInfoTick(symbol,tick);
   datetime server_calculated=TimeTradeServer();
   datetime last_quote_server=TimeCurrent();
   datetime gmt_now=TimeGMT();
   datetime local_now=TimeLocal();
   long calculated_offset=(long)server_calculated-(long)gmt_now;
   long quote_lag_ms=((long)server_calculated-(long)last_quote_server)*1000;
   string clock_quality=(MathAbs(quote_lag_ms)<=5000?"fresh_quote_crosscheck":"calculated_only");
   long age_ms=-1;
   double spread=0.0;
   string status="missing";

   if(ok && tick.time>0 && tick.bid>0 && tick.ask>=tick.bid)
   {
      age_ms=((long)server_calculated-(long)tick.time)*1000;
      spread=tick.ask-tick.bid;
      status=(age_ms<0?"future_tick":"quote_observed");
   }
   string path=g_root_dir+"\\quote_snapshots.csv";
   int h=OpenAppendCsv(path);
   if(h==INVALID_HANDLE) return;
   if(IsNewFile(h))
      FileWrite(h,"poll_sequence","symbol","capture_server_time_calculated",
                   "last_quote_server_time","capture_gmt_time","capture_local_time",
                   "calculated_server_minus_gmt_seconds","last_quote_lag_ms","clock_quality",
                   "tick_time_server","tick_time_msc_server","quote_age_calculated_ms",
                   "bid","ask","spread_price","last","volume","volume_real","tick_flags","status");
   FileWrite(h,(long)g_poll_count,symbol,ServerDateTime(server_calculated),
             ServerDateTime(last_quote_server),ServerDateTime(gmt_now),
             ServerDateTime(local_now),calculated_offset,quote_lag_ms,clock_quality,
             ok?ServerDateTime(tick.time):"",
             ok?(long)tick.time_msc:0,age_ms,
             ok?DoubleToString(tick.bid,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             ok?DoubleToString(tick.ask,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             ok?DoubleToString(spread,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             ok?DoubleToString(tick.last,(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS)):"",
             ok?(long)tick.volume:0,
             ok?DoubleToString(tick.volume_real,8):"",
             ok?(long)tick.flags:0,status);
   FileFlush(h);
   FileClose(h);
}

bool WriteTickBatch(const int index,MqlTick &ticks[],const int count,
                    const int copy_error,const int batch_sequence,
                    const string boundary_status,const int batch_returned_count,
                    const bool batch_capped,int &written_out)
{
   written_out=0;
   if(count<=0) return true;

   string symbol=g_symbols[index].symbol;
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   int handle=INVALID_HANDLE;
   string active_key="";
   int written=0;
   bool write_ok=true;
   datetime receive_server_calculated=TimeTradeServer();
   datetime last_quote_server=TimeCurrent();
   datetime receive_gmt=TimeGMT();
   datetime receive_local=TimeLocal();
   long offset_calculated=(long)receive_server_calculated-(long)receive_gmt;
   long quote_lag_ms=((long)receive_server_calculated-(long)last_quote_server)*1000;
   string clock_quality=(MathAbs(quote_lag_ms)<=5000?"fresh_quote_crosscheck":"calculated_only");

   for(int i=0;i<count;i++)
   {
      MqlTick tick=ticks[i];
      if(tick.time_msc<=0)
      {
         AppendBatchEvent("INVALID_TICK_TIME",symbol,"time_msc is zero or negative",
                          batch_sequence,0,0);
         write_ok=false;
         continue;
      }

      datetime tick_time=(datetime)(tick.time_msc/1000);
      string chunk_key=DateKey(tick_time)+"_"+HourKey(tick_time);
      if(chunk_key!=active_key)
      {
         if(handle!=INVALID_HANDLE)
         {
            FileFlush(handle);
            FileClose(handle);
         }
         active_key=chunk_key;
         string file=g_root_dir+"\\ticks_"+SafeName(symbol)+"_"+chunk_key+".csv";
         handle=OpenAppendCsv(file);
         if(handle==INVALID_HANDLE)
         {
            write_ok=false;
            AppendBatchEvent("TICK_CHUNK_OPEN_FAILED",symbol,"Cannot open tick chunk: "+file,
                             batch_sequence,(long)tick.time_msc,(long)tick.time_msc);
         }
         else if(IsNewFile(handle))
         {
            uint header_bytes=FileWrite(handle,"symbol","run_id","batch_sequence","tick_sequence",
                      "tick_time_server","tick_time_msc_server",
                      "receive_server_time_calculated","last_quote_server_time",
                      "receive_gmt_time","receive_local_time",
                      "calculated_server_minus_gmt_seconds","last_quote_lag_ms","clock_quality",
                      "tick_age_calculated_server_ms","flags","bid","ask","last",
                      "volume","volume_real","boundary_status","copy_error",
                      "batch_returned_count","batch_fresh_count","batch_capped");
            if(header_bytes==0)
            {
               write_ok=false;
               AppendBatchEvent("TICK_HEADER_WRITE_FAILED",symbol,
                                "Cannot write tick chunk header: "+file,batch_sequence,0,0);
               FileClose(handle);
               handle=INVALID_HANDLE;
            }
         }
      }

      if(handle==INVALID_HANDLE) continue;
      long age_ms=((long)receive_server_calculated-(long)tick.time)*1000;
      long next_sequence=g_symbols[index].tick_sequence+1;
      uint row_bytes=FileWrite(handle,symbol,g_run_id,(long)batch_sequence,
                next_sequence,
                ServerDateTime(tick_time),(long)tick.time_msc,
                ServerDateTime(receive_server_calculated),ServerDateTime(last_quote_server),
                ServerDateTime(receive_gmt),ServerDateTime(receive_local),
                offset_calculated,quote_lag_ms,clock_quality,age_ms,(long)tick.flags,
                DoubleToString(tick.bid,digits),DoubleToString(tick.ask,digits),
                DoubleToString(tick.last,digits),(long)tick.volume,
                DoubleToString(tick.volume_real,8),boundary_status,copy_error,
                batch_returned_count,count,batch_capped);
      if(row_bytes==0)
      {
         write_ok=false;
         AppendBatchEvent("TICK_ROW_WRITE_FAILED",symbol,
                          "FileWrite failed for tick sequence "+IntegerToString((int)next_sequence),
                          batch_sequence,(long)tick.time_msc,(long)tick.time_msc);
         break;
      }
      else
      {
         g_symbols[index].tick_sequence=next_sequence;
         written++;
      }
   }

   if(handle!=INVALID_HANDLE)
   {
      FileFlush(handle);
      FileClose(handle);
   }
   written_out=written;
   PrintFormat("TICK_BATCH symbol=%s batch=%d returned=%d fresh=%d written_new=%d error=%d boundary=%s capped=%s write_ok=%s",
               symbol,batch_sequence,batch_returned_count,count,written,copy_error,
               boundary_status,batch_capped?"true":"false",write_ok?"true":"false");
   return (write_ok && written==count);
}

void CollectTicks(const int index)
{
   string symbol=g_symbols[index].symbol;
   MqlTick current;
   if(g_symbols[index].cursor_stalled) return;

   if(!SymbolInfoTick(symbol,current))
   {
      AppendEvent("SYMBOL_INFO_TICK_FAILED",symbol,
                  "SymbolInfoTick failed: "+IntegerToString(GetLastError()));
      return;
   }

   ulong from_msc=0;
   bool initializing_cursor=!g_symbols[index].cursor_initialized;
   bool cursor_initialized_before=g_symbols[index].cursor_initialized;
   long cursor_msc_before=g_symbols[index].last_tick_msc;
   int cursor_occurrences_before=g_symbols[index].last_tick_msc_occurrences;
   if(initializing_cursor)
   {
      long anchor=(current.time_msc>0?current.time_msc:((long)current.time*1000));
      if(anchor<=0)
      {
         AppendEvent("NO_TICK_ANCHOR",symbol,"No valid current/last tick timestamp");
         return;
      }
      long lookback=(long)InpInitialTickLookbackMinutes*60*1000;
      long start_msc=anchor-lookback;
      if(start_msc<1) start_msc=1;
      from_msc=(ulong)start_msc;
   }
   else
   {
      long start_msc=g_symbols[index].last_tick_msc;
      if(start_msc<1) start_msc=1;
      from_msc=(ulong)start_msc;
   }

   MqlTick ticks[];
   ArrayResize(ticks,InpMaxTicksPerPoll);
   datetime call_started_server=TimeTradeServer();
   datetime call_started_gmt=TimeGMT();
   ulong call_started_us=GetMicrosecondCount();
   ResetLastError();
   int copied=CopyTicks(symbol,ticks,COPY_TICKS_ALL,from_msc,(uint)InpMaxTicksPerPoll);
   int copy_error=GetLastError();
   ulong call_finished_us=GetMicrosecondCount();
   datetime call_finished_server=TimeTradeServer();
   datetime call_finished_gmt=TimeGMT();

   if(copied<0)
   {
      AppendEvent("COPY_TICKS_ERROR",symbol,
                  "CopyTicks returned -1; error="+IntegerToString(copy_error));
      AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
          cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
          call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
          (int)g_symbols[index].batch_sequence,"ERROR","NOT_APPLICABLE",false,
          g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,0,"API_ERROR");
      return;
   }
   if(copied==0)
   {
      string api_status=(copy_error==0?"EMPTY":"EMPTY_ERROR");
      string outcome=(copy_error==0?"NO_NEW_TICKS":"EMPTY_WITH_ERROR");
      if(copy_error!=0)
         AppendEvent("COPY_TICKS_EMPTY_WITH_ERROR",symbol,
                     "CopyTicks returned zero; error="+IntegerToString(copy_error));
      else if(initializing_cursor)
         AppendEvent("TICK_CURSOR_WARMING",symbol,
                     "Initial lookback returned no rows; retrying the same bounded window");
      AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
          cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
          call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
          (int)g_symbols[index].batch_sequence,api_status,"NOT_APPLICABLE",false,
          g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,0,outcome);
      return;
   }

   if(initializing_cursor)
   {
      g_symbols[index].cursor_initialized=true;
      g_symbols[index].last_tick_msc=0;
      g_symbols[index].last_tick_msc_occurrences=0;
      g_symbols[index].last_tick_signature="";
   }

   int batch_sequence=(int)++g_symbols[index].batch_sequence;
   bool batch_capped=(copied>=InpMaxTicksPerPoll);
   string boundary_status=(initializing_cursor?"INITIAL_WINDOW":"VERIFIED");
   string api_status=(copy_error==0?"OK":"PARTIAL_ERROR");
   if(copy_error!=0)
      AppendEvent("COPY_TICKS_PARTIAL_ERROR",symbol,
                  StringFormat("copied=%d error=%d; returned data may be incomplete",copied,copy_error));

   long old_msc=g_symbols[index].last_tick_msc;
   int old_count=g_symbols[index].last_tick_msc_occurrences;
   string old_signature=g_symbols[index].last_tick_signature;
   int seen_old=0;
   bool boundary_verified=(old_msc==0);
   bool overlap_mismatch=false;
   long next_msc=old_msc;
   int next_count=old_count;
   string next_signature=old_signature;
   MqlTick fresh_ticks[];
   ArrayResize(fresh_ticks,copied);
   int fresh_count=0;

   for(int i=0;i<copied;i++)
   {
      long event_msc=ticks[i].time_msc;
      if(event_msc<=0)
      {
         AppendBatchEvent("INVALID_TICK_TIME",symbol,"Returned tick has zero/negative time_msc",
                          batch_sequence,from_msc,0);
         overlap_mismatch=true;
         continue;
      }

      if(old_msc>0 && event_msc<old_msc)
      {
         AppendBatchEvent("OUT_OF_ORDER_TICK",symbol,
                          "Returned tick precedes persisted cursor",
                          batch_sequence,from_msc,event_msc);
         overlap_mismatch=true;
         continue;
      }

      if(old_msc>0 && event_msc==old_msc && seen_old<old_count)
      {
         seen_old++;
         if(seen_old==old_count)
         {
            string observed_signature=TickSignature(ticks[i]);
            boundary_verified=(observed_signature==old_signature);
            if(!boundary_verified)
            {
               overlap_mismatch=true;
               AppendBatchEvent("CURSOR_BOUNDARY_MISMATCH",symbol,
                                "Last previously emitted tick at cursor timestamp differs on overlap",
                                batch_sequence,from_msc,event_msc);
            }
         }
         continue;
      }

      if(old_msc>0 && event_msc>old_msc && !boundary_verified)
         overlap_mismatch=true;

      if(event_msc>next_msc)
      {
         next_msc=event_msc;
         next_count=1;
      }
      else if(event_msc==next_msc)
      {
         next_count++;
      }
      else
      {
         AppendBatchEvent("NON_MONOTONIC_TICK_BATCH",symbol,
                          "Tick order moved backwards inside CopyTicks result",
                          batch_sequence,from_msc,event_msc);
         overlap_mismatch=true;
         continue;
      }

      next_signature=TickSignature(ticks[i]);
      fresh_ticks[fresh_count]=ticks[i];
      fresh_count++;
   }

   if(old_msc>0 && seen_old!=old_count)
   {
      overlap_mismatch=true;
      AppendBatchEvent("CURSOR_OVERLAP_MISMATCH",symbol,
          StringFormat("expected_old_occurrences=%d observed=%d; interval marked incomplete",
                       old_count,seen_old),
          batch_sequence,from_msc,next_msc);
   }

   if(overlap_mismatch)
   {
      boundary_status="UNVERIFIED";
      AppendBatchEvent("TICK_INTERVAL_QUALITY_DEGRADED",symbol,
          "Cursor overlap/order could not be fully verified; fresh raw rows are retained but not trusted",
          batch_sequence,from_msc,next_msc);
   }

   int written_count=0;
   bool persisted=WriteTickBatch(index,fresh_ticks,fresh_count,copy_error,batch_sequence,
                                 boundary_status,copied,batch_capped,written_count);
   if(!persisted)
   {
      g_symbols[index].cursor_stalled=true;
      AppendBatchEvent("TICK_BATCH_PERSISTENCE_FAILED",symbol,
          "One or more rows could not be persisted; cursor paused and interval marked incomplete",
          batch_sequence,from_msc,next_msc);
      AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
          cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
          call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
          batch_sequence,api_status,boundary_status,batch_capped,
          g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,
          written_count,"PERSISTENCE_FAILED");
      return;
   }

   if(copy_error!=0)
   {
      g_symbols[index].cursor_stalled=true;
      AppendBatchEvent("TICK_CURSOR_PAUSED_COPY_ERROR",symbol,
          "Rows were preserved, but CopyTicks reported an error; continuity is unproven so cursor will not advance",
          batch_sequence,from_msc,next_msc);
      AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
          cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
          call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
          batch_sequence,api_status,boundary_status,batch_capped,
          g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,
          written_count,"PARTIAL_API_ERROR_PAUSED");
      return;
   }

   if(overlap_mismatch)
   {
      g_symbols[index].cursor_stalled=true;
      AppendBatchEvent("TICK_CURSOR_PAUSED_UNVERIFIED",symbol,
          "Unverifiable overlap persisted as raw evidence; cursor remains at its previous verified boundary",
          batch_sequence,from_msc,next_msc);
      AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
          cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
          call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
          batch_sequence,api_status,boundary_status,batch_capped,
          g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,
          written_count,"UNVERIFIED_PAUSED");
      return;
   }

   if(next_msc>old_msc || (next_msc==old_msc && next_count>old_count))
   {
      g_symbols[index].last_tick_msc=next_msc;
      g_symbols[index].last_tick_msc_occurrences=next_count;
      g_symbols[index].last_tick_signature=next_signature;
   }

   string outcome="OK";
   if(batch_capped)
   {
      AppendBatchEvent("TICK_BATCH_CAP_HIT",symbol,
          StringFormat("returned=%d cap=%d; inclusive cursor will continue from the persisted occurrence boundary",
                       copied,InpMaxTicksPerPoll),
          batch_sequence,from_msc,next_msc);
      if(next_msc==old_msc && next_count==old_count)
      {
         g_symbols[index].cursor_stalled=true;
         outcome="CAP_NO_PROGRESS_PAUSED";
         AppendBatchEvent("TICK_CURSOR_STALLED",symbol,
             "Batch cap produced no cursor progress; symbol polling is paused to avoid duplicates or silent loss",
             batch_sequence,from_msc,next_msc);
      }
      else
         outcome="CAP_CONTINUE";
   }

   AppendTickPollMetric(symbol,from_msc,InpMaxTicksPerPoll,cursor_initialized_before,
       cursor_msc_before,cursor_occurrences_before,call_started_server,call_finished_server,
       call_started_gmt,call_finished_gmt,call_started_us,call_finished_us,copied,copy_error,
       batch_sequence,api_status,boundary_status,batch_capped,
       g_symbols[index].last_tick_msc,g_symbols[index].last_tick_msc_occurrences,
       written_count,outcome);
}

string TimeframeName(const ENUM_TIMEFRAMES timeframe)
{
   return EnumToString(timeframe);
}

bool WriteCompletedBars(const int bar_index)
{
   string symbol=g_bars[bar_index].symbol;
   ENUM_TIMEFRAMES timeframe=g_bars[bar_index].timeframe;
   MqlRates rates[];
   ArrayResize(rates,InpBarRecoveryCount);
   ArraySetAsSeries(rates,false);

   ResetLastError();
   int copied=CopyRates(symbol,timeframe,1,InpBarRecoveryCount,rates);
   int error=GetLastError();
   long synchronized=0;
   bool synchronization_known=SeriesInfoInteger(symbol,timeframe,SERIES_SYNCHRONIZED,synchronized);
   if(!synchronization_known || synchronized==0)
   {
      AppendEvent("BAR_SERIES_SYNC_PENDING",symbol+"_"+TimeframeName(timeframe),
          StringFormat("CopyRates copied=%d error=%d; SERIES_SYNCHRONIZED is not true; retry remains pending",
                       copied,error));
      return false;
   }
   if(copied<0)
   {
      AppendEvent("COPY_RATES_ERROR",symbol+"_"+TimeframeName(timeframe),
                  "CopyRates returned -1; error="+IntegerToString(error));
      return false;
   }
   if(copied==0)
   {
      AppendEvent("COPY_RATES_EMPTY",symbol+"_"+TimeframeName(timeframe),
                  "Synchronized series returned zero completed bars; retry remains pending");
      return false;
   }

   bool seed=(g_bars[bar_index].last_completed_bar_open==0);
   int written=0;
   bool write_ok=true;
   for(int i=0;i<copied;i++)
   {
      if(rates[i].time<=g_bars[bar_index].last_completed_bar_open) continue;

      datetime bar_time=rates[i].time;
      string file=g_root_dir+"\\bars_"+SafeName(symbol)+"_"+
                  TimeframeName(timeframe)+"_"+DateKey(bar_time)+".csv";
      int h=OpenAppendCsv(file);
      if(h==INVALID_HANDLE)
      {
         AppendEvent("BAR_CHUNK_OPEN_FAILED",symbol+"_"+TimeframeName(timeframe),
                     "Cannot open completed-bar chunk: "+file);
         write_ok=false;
         break;
      }
      if(IsNewFile(h))
      {
         uint header_bytes=FileWrite(h,"symbol","timeframe","bar_open_server_time","open","high","low","close",
                      "tick_volume","real_volume","spread_points","is_completed","is_historical_seed");
         if(header_bytes==0)
         {
            FileClose(h);
            AppendEvent("BAR_HEADER_WRITE_FAILED",symbol+"_"+TimeframeName(timeframe),
                        "Cannot write completed-bar CSV header: "+file);
            write_ok=false;
            break;
         }
      }
      int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
      uint row_bytes=FileWrite(h,symbol,TimeframeName(timeframe),ServerDateTime(bar_time),
                DoubleToString(rates[i].open,digits),DoubleToString(rates[i].high,digits),
                DoubleToString(rates[i].low,digits),DoubleToString(rates[i].close,digits),
                (long)rates[i].tick_volume,(long)rates[i].real_volume,
                (long)rates[i].spread,true,seed);
      FileFlush(h);
      FileClose(h);
      if(row_bytes==0)
      {
         AppendEvent("BAR_ROW_WRITE_FAILED",symbol+"_"+TimeframeName(timeframe),
                     "Could not persist completed bar: "+ServerDateTime(bar_time)+"; later bars will be retried");
         write_ok=false;
         break;
      }
      g_bars[bar_index].last_completed_bar_open=bar_time;
      written++;
   }

   if(!write_ok) return false;

   if(seed && copied<InpBarRecoveryCount)
      AppendEvent("BAR_HISTORY_AVAILABLE_SHORTER_THAN_REQUEST",symbol+"_"+TimeframeName(timeframe),
          StringFormat("series synchronized; requested=%d available=%d; current available-history limit accepted",
                       InpBarRecoveryCount,copied));
   if(copied>=InpBarRecoveryCount && written==InpBarRecoveryCount)
      AppendEvent("BAR_RECOVERY_LIMIT_REACHED",symbol+"_"+TimeframeName(timeframe),
                  "Recovery buffer filled; older missing bars may remain");
   if(written>0)
      PrintFormat("BAR_UPDATE symbol=%s timeframe=%s copied=%d newly_written=%d synchronized=true",
                  symbol,TimeframeName(timeframe),copied,written);
   return true;
}

void WriteFormingBarSnapshots()
{
   string path=g_root_dir+"\\forming_bars.csv";
   int handle=INVALID_HANDLE;
   for(int i=0;i<ArraySize(g_bars);i++)
   {
      MqlRates rates[];
      ArrayResize(rates,1);
      ArraySetAsSeries(rates,false);
      ResetLastError();
      int copied=CopyRates(g_bars[i].symbol,g_bars[i].timeframe,0,1,rates);
      int error=GetLastError();
      if(copied!=1)
      {
         AppendEvent("FORMING_BAR_READ_FAILED",
                     g_bars[i].symbol+"_"+TimeframeName(g_bars[i].timeframe),
                     StringFormat("CopyRates current bar copied=%d error=%d",copied,error));
         continue;
      }

      MqlRates bar=rates[0];
      int digits=(int)SymbolInfoInteger(g_bars[i].symbol,SYMBOL_DIGITS);
      string signature=StringFormat("%s|%s|%s|%s|%s|%I64u|%I64u|%d",
         ServerDateTime(bar.time),
         DoubleToString(bar.open,digits),DoubleToString(bar.high,digits),
         DoubleToString(bar.low,digits),DoubleToString(bar.close,digits),
         (ulong)bar.tick_volume,(ulong)bar.real_volume,(int)bar.spread);
      if(signature==g_bars[i].forming_signature) continue;

      if(handle==INVALID_HANDLE)
      {
         handle=OpenAppendCsv(path);
         if(handle==INVALID_HANDLE) break;
         if(IsNewFile(handle))
         {
            uint header_bytes=FileWrite(handle,"symbol","timeframe","bar_open_server_time",
                      "sampled_server_time_calculated","last_quote_server_time","open","high","low","close",
                      "tick_volume","real_volume","spread_points","status");
            if(header_bytes==0)
            {
               FileClose(handle);
               handle=INVALID_HANDLE;
               AppendEvent("FORMING_BAR_HEADER_WRITE_FAILED",g_bars[i].symbol,
                           "Cannot write forming-bar CSV header");
               break;
            }
         }
      }

      uint row_bytes=FileWrite(handle,g_bars[i].symbol,TimeframeName(g_bars[i].timeframe),
                ServerDateTime(bar.time),ServerDateTime(TimeTradeServer()),ServerDateTime(TimeCurrent()),
                DoubleToString(bar.open,digits),DoubleToString(bar.high,digits),
                DoubleToString(bar.low,digits),DoubleToString(bar.close,digits),
                (long)bar.tick_volume,(long)bar.real_volume,(long)bar.spread,"forming_sample");
      if(row_bytes==0)
      {
         AppendEvent("FORMING_BAR_ROW_WRITE_FAILED",g_bars[i].symbol,
                     "Could not persist forming-bar snapshot");
         continue;
      }
      g_bars[i].forming_signature=signature;
   }
   if(handle!=INVALID_HANDLE)
   {
      FileFlush(handle);
      FileClose(handle);
   }
}

void CollectBars()
{
   uint now_ms=GetTickCount();
   for(int i=0;i<ArraySize(g_bars);i++)
   {
      datetime current_open=iTime(g_bars[i].symbol,g_bars[i].timeframe,0);
      if(current_open<=0)
      {
         if(!g_bars[i].initialized)
         {
            AppendEvent("BAR_SERIES_NOT_READY",g_bars[i].symbol+"_"+TimeframeName(g_bars[i].timeframe),
                        "iTime returned zero");
            continue;
         }
      }
      else if(!g_bars[i].initialized)
      {
         g_bars[i].initialized=true;
         g_bars[i].current_bar_open=current_open;
         g_bars[i].last_completed_bar_open=0;
         g_bars[i].history_ready=false;
         g_bars[i].last_history_attempt_ms=0;
      }
      else if(current_open!=g_bars[i].current_bar_open)
      {
         g_bars[i].current_bar_open=current_open;
         g_bars[i].history_ready=false;
         g_bars[i].last_history_attempt_ms=0;
      }

      if(!g_bars[i].history_ready)
      {
         uint retry_ms=(uint)(InpBarRetrySeconds*1000);
         bool retry_due=(g_bars[i].last_history_attempt_ms==0 ||
                         (uint)(now_ms-g_bars[i].last_history_attempt_ms)>=retry_ms);
         if(retry_due)
         {
            g_bars[i].last_history_attempt_ms=now_ms;
            g_bars[i].history_ready=WriteCompletedBars(i);
            if(!g_bars[i].history_ready)
               AppendEvent("BAR_HISTORY_RETRY_PENDING",g_bars[i].symbol+"_"+TimeframeName(g_bars[i].timeframe),
                           StringFormat("Next CopyRates retry in %d seconds",InpBarRetrySeconds));
         }
      }
   }
}

void CheckSpecificationChanges(const int index)
{
   string current=BuildSpecFingerprint(g_symbols[index].symbol);
   if(StringLen(current)!=64)
   {
      g_symbols[index].cursor_stalled=true;
      AppendEvent("SPEC_FINGERPRINT_FAILED",g_symbols[index].symbol,
                  "Could not recompute SHA-256 contract fingerprint; symbol polling paused");
      return;
   }
   if(current!=g_symbols[index].spec_fingerprint)
   {
      WriteSymbolSpecification(g_symbols[index].symbol,"SPECIFICATION_CHANGED");
      g_symbols[index].spec_fingerprint=current;
      AppendEvent("SYMBOL_SPECIFICATION_CHANGED",g_symbols[index].symbol,
                  "New broker contract fingerprint observed");
   }
}

int OnInit()
{
   if(InpTimerMilliseconds<100 || InpTimerMilliseconds>10000)
   {
      Print("Invalid timer interval. Use 100..10000 ms.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpMaxTicksPerPoll<100 || InpMaxTicksPerPoll>100000)
   {
      Print("Invalid tick batch cap. Use 100..100000.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpInitialTickLookbackMinutes<1 || InpInitialTickLookbackMinutes>240)
   {
      Print("Invalid initial tick lookback. Use 1..240 minutes.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpBarRecoveryCount<10 || InpBarRecoveryCount>5000)
   {
      Print("Invalid bar recovery count. Use 10..5000.");
      return INIT_PARAMETERS_INCORRECT;
   }
   if(InpBarRetrySeconds<1 || InpBarRetrySeconds>60)
   {
      Print("Invalid bar retry interval. Use 1..60 seconds.");
      return INIT_PARAMETERS_INCORRECT;
   }

   g_company=AccountInfoString(ACCOUNT_COMPANY);
   g_server=AccountInfoString(ACCOUNT_SERVER);
   g_account_currency=AccountInfoString(ACCOUNT_CURRENCY);
   g_account_mode=AccountModeName();

   string company_upper=g_company;
   StringToUpper(company_upper);
   if(InpRequireHFMCompany && StringFind(company_upper,"HFM")<0)
   {
      PrintFormat("REFUSED: broker company does not contain HFM: %s",g_company);
      return INIT_FAILED;
   }
   if(g_account_mode!="DEMO" && g_account_mode!="LIVE")
   {
      PrintFormat("REFUSED: unsupported account mode: %s",g_account_mode);
      return INIT_FAILED;
   }

   string run_stamp=TimeToString(TimeLocal(),TIME_DATE|TIME_SECONDS);
   StringReplace(run_stamp,".","");
   StringReplace(run_stamp,":","");
   StringReplace(run_stamp," ","_");
   g_run_id=run_stamp+"_"+IntegerToString((int)GetTickCount());
   g_root_dir="JollaResearch\\HFM\\"+g_account_mode+"\\"+
              SafeName(g_server)+"\\"+g_run_id;

   AppendManifest("collector_name","JollaGoldReadOnlyCollector");
   AppendManifest("collector_version","1.05");
   AppendManifest("run_id",g_run_id);
   AppendManifest("account_mode",g_account_mode);
   AppendManifest("broker_company",g_company);
   AppendManifest("server",g_server);
   AppendManifest("account_currency",g_account_currency);
   AppendManifest("account_leverage",IntegerToString((int)AccountInfoInteger(ACCOUNT_LEVERAGE)));
   AppendManifest("account_margin_mode",EnumToString((ENUM_ACCOUNT_MARGIN_MODE)AccountInfoInteger(ACCOUNT_MARGIN_MODE)));
   AppendManifest("account_trade_allowed",AccountInfoInteger(ACCOUNT_TRADE_ALLOWED)?"true":"false");
   AppendManifest("account_expert_allowed",AccountInfoInteger(ACCOUNT_TRADE_EXPERT)?"true":"false");
   AppendManifest("terminal_trade_allowed",TerminalInfoInteger(TERMINAL_TRADE_ALLOWED)?"true":"false");
   AppendManifest("terminal_build",IntegerToString((int)TerminalInfoInteger(TERMINAL_BUILD)));
   AppendManifest("configured_symbols",InpSymbols);
   AppendManifest("timer_milliseconds",IntegerToString(InpTimerMilliseconds));
   AppendManifest("max_ticks_per_poll",IntegerToString(InpMaxTicksPerPoll));
   AppendManifest("bar_retry_seconds",IntegerToString(InpBarRetrySeconds));
   AppendManifest("initial_tick_lookback_minutes",IntegerToString(InpInitialTickLookbackMinutes));
   AppendManifest("run_status","STARTING");

   string raw_symbols[];
   int requested=StringSplit(InpSymbols,StringGetCharacter(",",0),raw_symbols);
   if(requested<=0)
   {
      Print("No symbols configured.");
      return INIT_PARAMETERS_INCORRECT;
   }

   ArrayResize(g_symbols,0);
   ArrayResize(g_bars,0);
   int active=0;
   for(int i=0;i<requested;i++)
   {
      StringTrimLeft(raw_symbols[i]);
      StringTrimRight(raw_symbols[i]);
      if(raw_symbols[i]=="") continue;

      if(!SymbolInfoInteger(raw_symbols[i],SYMBOL_SELECT))
      {
         AppendEvent("SYMBOL_NOT_IN_MARKET_WATCH",raw_symbols[i],
                     "Collector will not change Market Watch selection; add the symbol manually, then restart.");
         continue;
      }

      int n=ArraySize(g_symbols);
      ArrayResize(g_symbols,n+1);
      g_symbols[n].symbol=raw_symbols[i];
      g_symbols[n].cursor_initialized=false;
      g_symbols[n].cursor_stalled=false;
      g_symbols[n].last_tick_msc=0;
      g_symbols[n].last_tick_msc_occurrences=0;
      g_symbols[n].tick_sequence=0;
      g_symbols[n].batch_sequence=0;
      g_symbols[n].spec_fingerprint=BuildSpecFingerprint(raw_symbols[i]);
      g_symbols[n].last_tick_signature="";
      if(StringLen(g_symbols[n].spec_fingerprint)!=64)
      {
         AppendEvent("SPEC_FINGERPRINT_FAILED",raw_symbols[i],
                     "Could not compute SHA-256 contract fingerprint; symbol skipped");
         ArrayResize(g_symbols,n);
         continue;
      }

      WriteSymbolSpecification(raw_symbols[i],"RUN_START");
      WriteSessions(raw_symbols[i]);

      for(int tf=0;tf<5;tf++)
      {
         int b=ArraySize(g_bars);
         ArrayResize(g_bars,b+1);
         g_bars[b].symbol=raw_symbols[i];
         g_bars[b].timeframe=g_timeframes[tf];
         g_bars[b].current_bar_open=0;
         g_bars[b].last_completed_bar_open=0;
         g_bars[b].initialized=false;
         g_bars[b].history_ready=false;
         g_bars[b].last_history_attempt_ms=0;
         g_bars[b].forming_signature="";
      }
      active++;
   }

   if(active==0)
   {
      AppendManifest("run_status","FAILED_NO_SYMBOLS");
      Print("No configured HFM symbols are available in this terminal.");
      return INIT_FAILED;
   }

   if(!EventSetMillisecondTimer(InpTimerMilliseconds))
   {
      AppendEvent("TIMER_START_FAILED","",IntegerToString(GetLastError()));
      AppendManifest("run_status","FAILED_TIMER");
      return INIT_FAILED;
   }

   g_initialized=true;
   g_last_timer_ms=GetTickCount();
   AppendManifest("run_status","RUNNING");
   AppendManifest("start_server_time_calculated",ServerDateTime(TimeTradeServer()));
   AppendManifest("start_last_quote_server_time",ServerDateTime(TimeCurrent()));
   AppendManifest("start_gmt_time",ServerDateTime(TimeGMT()));
   PrintFormat("READ-ONLY gold collector started. Run=%s Symbols=%d Timer=%dms. No trade APIs are used.",
               g_run_id,active,InpTimerMilliseconds);
   return INIT_SUCCEEDED;
}

void OnTimer()
{
   if(!g_initialized) return;
   g_poll_count++;

   uint now_ms=GetTickCount();
   uint elapsed=now_ms-g_last_timer_ms;
   g_last_timer_ms=now_ms;
   if(g_poll_count>1 && elapsed>(uint)(InpTimerMilliseconds*3))
      AppendEvent("TIMER_LAG","",StringFormat("elapsed_ms=%u expected_ms=%d",elapsed,InpTimerMilliseconds));

   bool connected=(bool)TerminalInfoInteger(TERMINAL_CONNECTED);
   if(!g_connection_state_initialized)
   {
      g_connection_state_initialized=true;
      g_last_terminal_connected=connected;
      AppendEvent(connected?"TERMINAL_CONNECTED":"TERMINAL_DISCONNECTED","",
                  "Initial terminal connection state");
   }
   else if(connected!=g_last_terminal_connected)
   {
      g_last_terminal_connected=connected;
      AppendEvent(connected?"TERMINAL_RECONNECTED":"TERMINAL_DISCONNECTED","",
                  "Terminal connection state changed");
   }

   for(int i=0;i<ArraySize(g_symbols);i++)
   {
      CollectTicks(i);
      CheckSpecificationChanges(i);
   }

   CollectBars();

   datetime local_now=TimeLocal();
   if(g_last_clock_sample==0 || (local_now-g_last_clock_sample)>=InpClockSampleSeconds)
   {
      WriteClockSample();
      for(int i=0;i<ArraySize(g_symbols);i++)
         WriteQuoteSnapshot(i);
      WriteFormingBarSnapshots();
   }

   if(g_poll_count%100==0)
      PrintFormat("COLLECTOR_HEARTBEAT run=%s polls=%d server_calculated=%s",
                  g_run_id,g_poll_count,ServerDateTime(TimeTradeServer()));
}

void OnDeinit(const int reason)
{
   if(g_initialized)
   {
      EventKillTimer();
      AppendManifest("run_status","STOPPED");
      AppendManifest("stop_reason",IntegerToString(reason));
      AppendManifest("stop_server_time_calculated",ServerDateTime(TimeTradeServer()));
      AppendManifest("stop_last_quote_server_time",ServerDateTime(TimeCurrent()));
      AppendManifest("stop_gmt_time",ServerDateTime(TimeGMT()));
      AppendManifest("poll_count",IntegerToString(g_poll_count));
      AppendManifest("deinit_local_time",ServerDateTime(TimeLocal()));
      AppendEvent("COLLECTOR_STOPPED","",StringFormat("reason=%d",reason));
      PrintFormat("READ-ONLY gold collector stopped. Run=%s Polls=%d",
                  g_run_id,g_poll_count);
   }
}
