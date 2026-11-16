#property strict
#property version   "1.00"
#property description "Jolla XAUUSD Snapshot Exporter - read-only MT5 market observations."

input string InpExpectedCompanyToken = "HFM";
input string InpExpectedAccountMode  = "LIVE";
input string InpExpectedServer       = "HFMarketsKE-Live2";
input string InpSymbol               = "XAUUSD";
input int    InpTimerSeconds         = 5;
input int    InpBarsPerTimeframe     = 64;
input int    InpTickSampleCount      = 0;
input int    InpMaxQuoteAgeSeconds   = 30;
input int    InpMaxBuildAttempts     = 3;

#define EXPORTER_VERSION "1.0.0"
#define INPUT_SCHEMA_VERSION "xauusd.market-state.v1"
#define HANDOFF_PROTOCOL_VERSION "jolla.snapshot-handoff.v1"

ENUM_TIMEFRAMES g_timeframes[5] =
  {PERIOD_M1,PERIOD_M5,PERIOD_M15,PERIOD_H1,PERIOD_H4};

string   g_company="";
string   g_server="";
string   g_account_currency="";
string   g_account_mode="";
string   g_schema_account_mode="";
string   g_spec_fingerprint="";
string   g_run_id="";
string   g_cached_snapshot_id="";
string   g_cached_snapshot_payload="";
datetime g_cached_snapshot_server_time=0;
string   g_pending_dir="";
datetime g_last_seen_m15_open=0;
datetime g_pending_m15_open=0;
datetime g_last_tick_sample_m15_open=0;
MqlTick  g_cached_sample_ticks[];
int      g_cached_sample_count=0;
bool     g_cached_sample_capped=false;
bool     g_cached_sample_failed=false;
ulong    g_cached_copyticks_duration_us=0;
ulong    g_copyrates_duration_us=0;
int      g_copyrates_request_count=0;
int      g_pending_attempts=0;
bool     g_ready=false;

// -----------------------------------------------------------------------------
// JSON and time helpers
// -----------------------------------------------------------------------------
string JsonEscape(const string value)
{
   string result="";
   int length=StringLen(value);
   for(int i=0;i<length;i++)
   {
      ushort ch=(ushort)StringGetCharacter(value,i);
      if(ch==34)       result+="\\\"";
      else if(ch==92)  result+="\\\\";
      else if(ch==8)   result+="\\b";
      else if(ch==9)   result+="\\t";
      else if(ch==10)  result+="\\n";
      else if(ch==12)  result+="\\f";
      else if(ch==13)  result+="\\r";
      else if(ch<32 || ch>126) result+=StringFormat("\\u%04X",(int)ch);
      else                  result+=StringSubstr(value,i,1);
   }
   return result;
}

string JQ(const string value)
{
   return "\""+JsonEscape(value)+"\"";
}

string JI(const long value)
{
   return StringFormat("%I64d",value);
}

string JU(const ulong value)
{
   return StringFormat("%I64u",value);
}

string JD(const double value,const int digits)
{
   return DoubleToString(value,digits);
}

string JNullableDouble(const double value,const int digits,const bool valid)
{
   if(!valid || !MathIsValidNumber(value)) return "null";
   return JD(value,digits);
}

string IsoTime(const datetime value)
{
   MqlDateTime dt;
   TimeToStruct(value,dt);
   return StringFormat("%04d-%02d-%02dT%02d:%02d:%02d",
                       dt.year,dt.mon,dt.day,dt.hour,dt.min,dt.sec);
}

string IsoTimeWithOffset(const datetime value,const long offset_seconds)
{
   long total_minutes=(long)MathRound((double)offset_seconds/60.0);
   string sign=(total_minutes<0?"-":"+");
   long absolute_minutes=(long)MathAbs((double)total_minutes);
   int hours=(int)(absolute_minutes/60);
   int minutes=(int)(absolute_minutes%60);
   return IsoTime(value)+StringFormat("%s%02d:%02d",sign,hours,minutes);
}

string ServerTime(const datetime value)
{
   return TimeToString(value,TIME_DATE|TIME_SECONDS);
}

string TimePointJson(const string value,const string clock,
                     const string quality,const string source)
{
   return "{\"value\":"+JQ(value)+
          ",\"clock\":"+JQ(clock)+
          ",\"quality\":"+JQ(quality)+
          ",\"source\":"+JQ(source)+"}";
}

string ServerTimePoint(const datetime value,const string source)
{
   return TimePointJson(IsoTime(value),"broker_server","observed",source);
}

string SafeComponent(string value)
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

string MakeRunId()
{
   string stamp=TimeToString(TimeLocal(),TIME_DATE|TIME_MINUTES);
   StringReplace(stamp,".","");
   StringReplace(stamp,":","");
   StringReplace(stamp," ","_");
   return "run_"+stamp+"_"+JU((ulong)ChartID())+"_"+StringFormat("%u",GetTickCount());
}

string MakeSnapshotId(const datetime completed_m15_open)
{
   string stamp=TimeToString(completed_m15_open,TIME_DATE|TIME_MINUTES);
   StringReplace(stamp,".","");
   StringReplace(stamp,":","");
   StringReplace(stamp," ","_");
   return "XAUUSD_"+stamp+"_"+g_run_id;
}

// -----------------------------------------------------------------------------
// Filesystem helpers. The directory tree is exporter-owned and separate from
// the collector's JollaResearch/HFM tree.
// -----------------------------------------------------------------------------
bool EnsureCommonFolder(const string path)
{
   ResetLastError();
   if(FolderCreate(path,FILE_COMMON)) return true;

   ResetLastError();
   bool exists_as_file=FileIsExist(path,FILE_COMMON);
   int error=GetLastError();
   if(!exists_as_file && error==5018) return true;

   PrintFormat("EXPORTER_FOLDER_ERROR path=%s error=%d",path,error);
   return false;
}

bool EnsureOutputTree()
{
   string parts[7];
   parts[0]="JollaResearch";
   parts[1]="JollaResearch\\QwenShadow";
   string base="JollaResearch\\QwenShadow\\"+g_account_mode+
               "\\"+SafeComponent(g_server)+"\\XAUUSD";
   parts[2]="JollaResearch\\QwenShadow\\"+g_account_mode;
   parts[3]="JollaResearch\\QwenShadow\\"+g_account_mode+
            "\\"+SafeComponent(g_server);
   parts[4]=base;
   parts[5]=base+"\\"+g_run_id;
   parts[6]=parts[5]+"\\pending";

   for(int i=0;i<ArraySize(parts);i++)
      if(!EnsureCommonFolder(parts[i])) return false;

   g_pending_dir=parts[6];
   return true;
}

bool WriteClosedUtf8File(const string relative_path,const string content,
                         long &bytes_written)
{
   bytes_written=0;
   if(FileIsExist(relative_path,FILE_COMMON))
   {
      PrintFormat("EXPORTER_REFUSE_OVERWRITE path=%s",relative_path);
      return false;
   }

   ResetLastError();
   int handle=FileOpen(relative_path,
                       FILE_WRITE|FILE_TXT|FILE_ANSI|FILE_COMMON,
                       0,CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("EXPORTER_FILE_OPEN_ERROR path=%s error=%d",
                  relative_path,GetLastError());
      return false;
   }

   uint written=FileWriteString(handle,content);
   FileFlush(handle);
   ulong file_size=FileSize(handle);
   FileClose(handle);

   if(written==0 || file_size==0 || (ulong)written!=file_size)
   {
      PrintFormat("EXPORTER_FILE_WRITE_ERROR path=%s written=%u size=%I64u",
                  relative_path,written,file_size);
      return false;
   }

   bytes_written=(long)file_size;
   return true;
}

// -----------------------------------------------------------------------------
// Contract fingerprint. This uses the same input fields/order as the v1.05
// collector's BuildSpecFingerprint; no collector file is read.
// -----------------------------------------------------------------------------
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

string BuildInstrumentJson(const datetime observed_server)
{
   string symbol=InpSymbol;
   int digits=(int)SymbolInfoInteger(symbol,SYMBOL_DIGITS);
   double point=SymbolInfoDouble(symbol,SYMBOL_POINT);
   double contract_size=SymbolInfoDouble(symbol,SYMBOL_TRADE_CONTRACT_SIZE);
   double tick_size=SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_SIZE);
   double volume_min=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MIN);
   double volume_max=SymbolInfoDouble(symbol,SYMBOL_VOLUME_MAX);
   double volume_step=SymbolInfoDouble(symbol,SYMBOL_VOLUME_STEP);
   double volume_limit=SymbolInfoDouble(symbol,SYMBOL_VOLUME_LIMIT);

   string result="{";
   result+="\"broker_company\":"+JQ(g_company);
   result+=",\"server\":"+JQ(g_server);
   result+=",\"account_mode\":"+JQ(g_schema_account_mode);
   result+=",\"account_currency\":"+JQ(g_account_currency);
   result+=",\"symbol\":"+JQ(symbol);
   result+=",\"description\":"+JQ(SymbolInfoString(symbol,SYMBOL_DESCRIPTION));
   result+=",\"symbol_path\":"+JQ(SymbolInfoString(symbol,SYMBOL_PATH));
   result+=",\"instrument_class\":\"unknown\"";
   result+=",\"quote_currency\":null";
   result+=",\"profit_currency\":"+JQ(SymbolInfoString(symbol,SYMBOL_CURRENCY_PROFIT));
   result+=",\"margin_currency\":"+JQ(SymbolInfoString(symbol,SYMBOL_CURRENCY_MARGIN));
   result+=",\"contract_fingerprint\":"+JQ(g_spec_fingerprint);
   result+=",\"digits\":"+JI(digits);
   result+=",\"point\":"+JNullableDouble(point,10,point>0.0);
   result+=",\"contract_size\":"+JD(contract_size,10);
   result+=",\"tick_size\":"+JD(tick_size,10);
   result+=",\"tick_value_profit_account_currency\":"+
             JNullableDouble(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_PROFIT),10,
                             SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_PROFIT)!=0.0);
   result+=",\"tick_value_loss_account_currency\":"+
             JNullableDouble(SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_LOSS),10,
                             SymbolInfoDouble(symbol,SYMBOL_TRADE_TICK_VALUE_LOSS)!=0.0);
   result+=",\"volume_min\":"+JNullableDouble(volume_min,8,volume_min>0.0);
   result+=",\"volume_max\":"+JNullableDouble(volume_max,8,volume_max>0.0);
   result+=",\"volume_step\":"+JNullableDouble(volume_step,8,volume_step>0.0);
   result+=",\"volume_limit\":"+JNullableDouble(volume_limit,8,volume_limit>0.0);
   result+=",\"trade_mode\":"+JQ(EnumToString((ENUM_SYMBOL_TRADE_MODE)SymbolInfoInteger(symbol,SYMBOL_TRADE_MODE)));
   result+=",\"execution_mode\":"+JQ(EnumToString((ENUM_SYMBOL_TRADE_EXECUTION)SymbolInfoInteger(symbol,SYMBOL_TRADE_EXEMODE)));
   result+=",\"filling_mode_flags\":"+JI(SymbolInfoInteger(symbol,SYMBOL_FILLING_MODE));
   result+=",\"swap_mode\":"+JQ(EnumToString((ENUM_SYMBOL_SWAP_MODE)SymbolInfoInteger(symbol,SYMBOL_SWAP_MODE)));
   result+=",\"swap_long\":"+JD(SymbolInfoDouble(symbol,SYMBOL_SWAP_LONG),8);
   result+=",\"swap_short\":"+JD(SymbolInfoDouble(symbol,SYMBOL_SWAP_SHORT),8);
   result+=",\"stops_level_points\":"+JI(SymbolInfoInteger(symbol,SYMBOL_TRADE_STOPS_LEVEL));
   result+=",\"freeze_level_points\":"+JI(SymbolInfoInteger(symbol,SYMBOL_TRADE_FREEZE_LEVEL));
   result+=",\"spec_observed_at\":"+ServerTimePoint(observed_server,"SymbolInfo*");
   result+="}";
   return result;
}

// -----------------------------------------------------------------------------
// Bounded bars. CopyRates returns oldest records first in physical array order.
// The snapshot is rejected unless all requested records and the forming bar
// are available and the series reports synchronized.
// -----------------------------------------------------------------------------
bool SeriesIsSynchronized(const ENUM_TIMEFRAMES timeframe)
{
   long synchronized=0;
   if(!SeriesInfoInteger(InpSymbol,timeframe,SERIES_SYNCHRONIZED,synchronized))
      return false;
   return (synchronized!=0);
}

string BarJson(const MqlRates &bar,const bool forming,const long offset_seconds)
{
   string result="{";
   string bar_time=(forming?IsoTimeWithOffset(bar.time,offset_seconds):IsoTime(bar.time));
   result+="\"bar_open_server_time\":"+JQ(bar_time);
   result+=",\"open\":"+JD(bar.open,(int)SymbolInfoInteger(InpSymbol,SYMBOL_DIGITS));
   result+=",\"high\":"+JD(bar.high,(int)SymbolInfoInteger(InpSymbol,SYMBOL_DIGITS));
   result+=",\"low\":"+JD(bar.low,(int)SymbolInfoInteger(InpSymbol,SYMBOL_DIGITS));
   result+=",\"close\":"+JD(bar.close,(int)SymbolInfoInteger(InpSymbol,SYMBOL_DIGITS));
   result+=",\"tick_volume\":"+JI(bar.tick_volume);
   result+=",\"real_volume\":"+JI(bar.real_volume);
   result+=",\"spread_points\":"+JI(bar.spread);
   result+="}";
   return result;
}

bool BuildBarSeriesJson(const ENUM_TIMEFRAMES timeframe,string &json,
                        const long offset_seconds)
{
   json="";
   MqlRates completed[];
   ArrayResize(completed,InpBarsPerTimeframe);
   ArraySetAsSeries(completed,false);

   ulong started_us=GetMicrosecondCount();
   ResetLastError();
   int copied=CopyRates(InpSymbol,timeframe,1,InpBarsPerTimeframe,completed);
   int copy_error=GetLastError();
   g_copyrates_duration_us+=GetMicrosecondCount()-started_us;
   g_copyrates_request_count++;
   if(copied!=InpBarsPerTimeframe || copy_error!=0)
   {
      PrintFormat("SNAPSHOT_COPYRATES_FAILED timeframe=%s kind=completed copied=%d error=%d duration_ms=%.3f",
                  EnumToString(timeframe),copied,copy_error,
                  (double)(GetMicrosecondCount()-started_us)/1000.0);
      return false;
   }
   if(!SeriesIsSynchronized(timeframe)) return false;

   MqlRates forming[];
   ArrayResize(forming,1);
   ArraySetAsSeries(forming,false);
   started_us=GetMicrosecondCount();
   ResetLastError();
   int forming_copied=CopyRates(InpSymbol,timeframe,0,1,forming);
   int forming_error=GetLastError();
   g_copyrates_duration_us+=GetMicrosecondCount()-started_us;
   g_copyrates_request_count++;
   if(forming_copied!=1 || forming_error!=0)
   {
      PrintFormat("SNAPSHOT_COPYRATES_FAILED timeframe=%s kind=forming copied=%d error=%d duration_ms=%.3f",
                  EnumToString(timeframe),forming_copied,forming_error,
                  (double)(GetMicrosecondCount()-started_us)/1000.0);
      return false;
   }
   if(!SeriesIsSynchronized(timeframe)) return false;

   string bars="[";
   for(int i=0;i<copied;i++)
   {
      MqlRates bar=completed[i];
      if(bar.time<=0 || bar.open<=0 || bar.high<=0 || bar.low<=0 || bar.close<=0 ||
         bar.high<MathMax(bar.open,bar.close) || bar.low>MathMin(bar.open,bar.close) ||
         bar.low>bar.high || bar.tick_volume<0 || bar.real_volume<0 || bar.spread<0)
         return false;

      if(i>0) bars+=",";
      bars+=BarJson(bar,false,offset_seconds);
   }

   MqlRates current=forming[0];
   if(current.time<=0 || current.open<=0 || current.high<=0 || current.low<=0 ||
      current.close<=0 || current.high<MathMax(current.open,current.close) ||
      current.low>MathMin(current.open,current.close) || current.low>current.high ||
      current.tick_volume<0 || current.real_volume<0 || current.spread<0)
      return false;

   json="{\"status\":\"complete\",\"completed_bars\":"+bars+
        "],\"forming_bar\":"+BarJson(current,true,offset_seconds)+
        ",\"raw_chunk_refs\":[]}";
   return true;
}

// -----------------------------------------------------------------------------
// Recent bounded tick sample. This is deliberately not a rolling cursor.
// A successful sample is still marked incomplete because continuity is not
// established by a small tail sample.
// -----------------------------------------------------------------------------
double Quantile(double &values[],const double percentile)
{
   int count=ArraySize(values);
   if(count<=0) return 0.0;

   double sorted[];
   ArrayResize(sorted,count);
   ArrayCopy(sorted,values);
   ArraySort(sorted);

   int index=(int)MathCeil(percentile*(double)count)-1;
   if(index<0) index=0;
   if(index>=count) index=count-1;
   return sorted[index];
}

string NullableQuantile(double &values[],const double percentile)
{
   if(ArraySize(values)<=0) return "null";
   return JD(Quantile(values,percentile),6);
}

string BuildTicksJson(const MqlTick &ticks[],const int copied,
                      const bool batch_capped,const bool call_failed)
{
   string from_server="null";
   string to_server="null";
   if(copied>0)
   {
      from_server=JQ(IsoTime((datetime)(ticks[0].time_msc/1000)));
      to_server=JQ(IsoTime((datetime)(ticks[copied-1].time_msc/1000)));
   }

   double intervals[];
   double spreads[];
   long quote_update_count=0;
   ArrayResize(intervals,0);
   ArrayResize(spreads,0);

   for(int i=0;i<copied;i++)
   {
      if((ticks[i].flags & (TICK_FLAG_BID|TICK_FLAG_ASK))!=0)
         quote_update_count++;

      if(ticks[i].bid>0.0 && ticks[i].ask>=ticks[i].bid)
      {
         int n=ArraySize(spreads);
         ArrayResize(spreads,n+1);
         spreads[n]=ticks[i].ask-ticks[i].bid;
      }
      if(i>0 && ticks[i].time_msc>=ticks[i-1].time_msc)
      {
         int n=ArraySize(intervals);
         ArrayResize(intervals,n+1);
         intervals[n]=(double)(ticks[i].time_msc-ticks[i-1].time_msc);
      }
   }

   string cursor_status=(copied>0?"incomplete":(call_failed?"stalled":"not_started"));
   string summary="{";
   summary+="\"median_intertick_ms\":"+NullableQuantile(intervals,0.50);
   summary+=",\"p95_intertick_ms\":"+NullableQuantile(intervals,0.95);
   summary+=",\"p99_intertick_ms\":"+NullableQuantile(intervals,0.99);
   summary+=",\"median_spread_price\":"+NullableQuantile(spreads,0.50);
   summary+=",\"p95_spread_price\":"+NullableQuantile(spreads,0.95);
   summary+=",\"p99_spread_price\":"+NullableQuantile(spreads,0.99);

   double update_rate=0.0;
   bool rate_valid=(quote_update_count>0 && copied>1 &&
                    ticks[copied-1].time_msc>ticks[0].time_msc);
   if(rate_valid)
      update_rate=(double)quote_update_count/
                  (((double)(ticks[copied-1].time_msc-ticks[0].time_msc))/60000.0);
   summary+=",\"quote_update_rate_per_minute\":"+
            JNullableDouble(update_rate,6,rate_valid);
   summary+="}";

   return "{\"from_server\":"+from_server+
          ",\"to_server\":"+to_server+
          ",\"count\":"+JI(copied)+
          ",\"last_sequence\":null"+
          ",\"batch_cap_hit\":"+(batch_capped?"true":"false")+
          ",\"cursor_status\":"+JQ(cursor_status)+
          ",\"summary\":"+summary+
          ",\"raw_chunk_refs\":[]}";
}

string MeasurementJson(const string name,const string value_json,
                       const string unit,const string window,
                       const string formula_id,const string quality,
                       const datetime observed_server,const string input_ref)
{
   return "{\"name\":"+JQ(name)+
          ",\"value\":"+value_json+
          ",\"unit\":"+JQ(unit)+
          ",\"window\":"+JQ(window)+
          ",\"formula_id\":"+JQ(formula_id)+
          ",\"formula_version\":\"1\""+
          ",\"observed_at\":"+ServerTimePoint(observed_server,"MT5 direct observation")+
          ",\"input_refs\":["+JQ(input_ref)+"]"+
          ",\"quality\":"+JQ(quality)+"}";
}

string QualityIssueJson(const string code,const string field,
                        const string detail,const datetime observed_server)
{
   return "{\"code\":"+JQ(code)+
          ",\"severity\":\"warning\""+
          ",\"field\":"+JQ(field)+
          ",\"observed_at\":"+ServerTimePoint(observed_server,"MT5 direct observation")+
          ",\"detail\":"+JQ(detail)+"}";
}

string BuildClockJson(const datetime server_now,const datetime gmt_now,
                      const datetime local_now)
{
   long offset_seconds=(long)server_now-(long)gmt_now;
   datetime utc_estimate=(datetime)((long)server_now-offset_seconds);
   string result="{";
   result+="\"server_time\":"+ServerTimePoint(server_now,"TimeTradeServer");
   result+=",\"utc_estimate\":"+
           TimePointJson(IsoTime(utc_estimate)+"Z","utc","estimated",
                         "TimeTradeServer minus TimeGMT");
   result+=",\"local_time\":"+
           TimePointJson(IsoTime(local_now),"system_local","observed","TimeLocal");
   result+=",\"server_minus_gmt_seconds\":"+JI(offset_seconds);
   result+=",\"offset_quality\":\"estimated\"";
   result+=",\"offset_observed_at\":"+
           ServerTimePoint(server_now,"TimeTradeServer and TimeGMT");
   result+=",\"offset_history_ref\":null";
   result+="}";
   return result;
}

string BuildQuoteJson(const MqlTick &tick,const datetime server_now,const long age_ms,
                      const double spread_price,
                      const double spread_points,const int digits,
                      const long offset_seconds)
{
   long tick_time_msc=(long)tick.time_msc;
   datetime utc_tick=(datetime)((long)tick.time-offset_seconds);
   string result="{";
   result+="\"bid\":"+JD(tick.bid,digits);
   result+=",\"ask\":"+JD(tick.ask,digits);
   result+=",\"mid\":"+JD((tick.bid+tick.ask)/2.0,digits);
   result+=",\"spread_price\":"+JD(spread_price,digits);
   result+=",\"spread_points\":"+JD(spread_points,4);
   result+=",\"tick_time_server\":"+JQ(IsoTime(tick.time));
   result+=",\"tick_time_msc_server\":"+JI(tick_time_msc);
   result+=",\"tick_time_utc_estimate\":"+JQ(IsoTime(utc_tick)+"Z");
   result+=",\"received_at\":"+ServerTimePoint(server_now,"TimeTradeServer");
   result+=",\"age_ms\":"+JI(age_ms);
   result+=",\"status\":\"fresh\"";
   result+="}";
   return result;
}

string BuildSnapshotJson(const string snapshot_id,
                         const datetime server_now,const datetime gmt_now,
                         const datetime local_now,const long offset_seconds,
                         const MqlTick &quote_tick,
                         const long quote_age_ms,const double spread_price,
                         const double spread_points,const string &bars_json[],
                         const MqlTick &sample_ticks[],const int sample_count,
                         const bool sample_capped,const bool sample_failed,
                         const ulong copy_ticks_duration_us)
{
   int digits=(int)SymbolInfoInteger(InpSymbol,SYMBOL_DIGITS);
   string tick_json=BuildTicksJson(sample_ticks,sample_count,
                                   sample_capped,sample_failed);

   string tick_measurement_quality=(InpTickSampleCount==0?"incomplete":
                                    (sample_failed?"invalid":"valid"));
   string measurements="[";
   measurements+=MeasurementJson("last_price",
      JNullableDouble(quote_tick.last,digits,quote_tick.last>0.0),
      "price","latest_quote","mql5.mqltick.last",
      (quote_tick.last>0.0?"valid":"unknown"),server_now,"quote_tick.last");
   measurements+=","+MeasurementJson("quote_tick_flags",JI((long)quote_tick.flags),
      "bitmask","latest_quote","mql5.mqltick.flags","valid",
      server_now,"quote_tick.flags");
   measurements+=","+MeasurementJson("quote_tick_volume",JU(quote_tick.volume),
      "broker_reported_volume","latest_quote","mql5.mqltick.volume","valid",
      server_now,"quote_tick.volume");
   measurements+=","+MeasurementJson("copyticks_duration_ms",
      JNullableDouble((double)copy_ticks_duration_us/1000.0,3,InpTickSampleCount>0),"milliseconds",
      "one_bounded_snapshot_sample","mql5.copyticks.duration",
      tick_measurement_quality,
      server_now,"CopyTicks.duration");
   measurements+=","+MeasurementJson("copyticks_sample_count",JI(sample_count),
      "ticks","one_bounded_snapshot_sample","mql5.copyticks.count",
      tick_measurement_quality,
      server_now,"CopyTicks.returned_count");
   measurements+=","+MeasurementJson("copyrates_duration_ms",
      JD((double)g_copyrates_duration_us/1000.0,3),"milliseconds",
      "one_snapshot_build","mql5.copyrates.duration","valid",
      server_now,"CopyRates.duration");
   measurements+=","+MeasurementJson("copyrates_request_count",
      JI(g_copyrates_request_count),"requests",
      "one_snapshot_build","mql5.copyrates.request_count","valid",
      server_now,"CopyRates.request_count");
   measurements+="]";

   string issues="[";
   if(InpTickSampleCount==0)
      issues+=QualityIssueJson("TICK_SAMPLE_DISABLED","ticks",
         "CopyTicks sampling is disabled by default to minimize shared-terminal history load.",
         server_now);
   else
      issues+=QualityIssueJson("TICK_SAMPLE_NOT_CONTINUOUS","ticks",
         "The bounded recent sample is descriptive and does not prove continuous tick coverage.",
         server_now);
   issues+=","+QualityIssueJson("EXTERNAL_CONTEXT_NOT_CONFIGURED","external_context",
      "No macro, economic-event or news provider is connected to this exporter.",
      server_now);
   issues+=","+QualityIssueJson("SESSION_SCHEDULE_NOT_MATERIALIZED","sessions",
      "The v1 snapshot stores schedule references; no verified schedule reference is configured.",
      server_now);
   issues+=","+QualityIssueJson("INSTRUMENT_CLASS_UNCLASSIFIED","instrument.instrument_class",
      "The instrument class is not inferred from the symbol name; it remains unknown.",
      server_now);
   if(sample_failed)
      issues+=","+QualityIssueJson("COPYTICKS_SAMPLE_FAILED","ticks",
         "CopyTicks failed or returned no usable history during this snapshot attempt.",
         server_now);
   issues+="]";

   string bars="{";
   bars+="\"M1\":"+bars_json[0];
   bars+=",\"M5\":"+bars_json[1];
   bars+=",\"M15\":"+bars_json[2];
   bars+=",\"H1\":"+bars_json[3];
   bars+=",\"H4\":"+bars_json[4];
   bars+="}";

   string root="{";
   root+="\"schema_version\":"+JQ(INPUT_SCHEMA_VERSION);
   root+=",\"snapshot_id\":"+JQ(snapshot_id);
   root+=",\"captured_at\":"+ServerTimePoint(server_now,"TimeTradeServer");
   root+=",\"decision_scope\":{\"kind\":\"entry\",\"symbol\":\"XAUUSD\",\"horizon\":\"M15\",\"position_ref\":null}";
   root+=",\"instrument\":"+BuildInstrumentJson(server_now);
   root+=",\"clock\":"+BuildClockJson(server_now,gmt_now,local_now);
   root+=",\"quote\":"+BuildQuoteJson(quote_tick,server_now,quote_age_ms,
                                        spread_price,spread_points,digits,offset_seconds);
   root+=",\"bars\":"+bars;
   root+=",\"ticks\":"+tick_json;
   root+=",\"measurements\":"+measurements;
   root+=",\"sessions\":{\"quote_schedule_ref\":null,\"trade_schedule_ref\":null,"+
         "\"empirical_state\":\"not_measured\",\"session_label\":null}";
   root+=",\"external_context\":{\"macro\":[],\"events\":[],\"news\":[]}";
   root+=",\"data_quality\":{\"status\":\"degraded\",\"issues\":"+issues+"}";
   string tick_version=(InpTickSampleCount>0?"recent-ticks-64-v1":"ticks-disabled-v1");
   root+=",\"provenance\":{\"collector_build\":\"not_applicable_independent_exporter\","+
         "\"source_refs\":[\"MT5_DIRECT_API\"],"+
         "\"calculation_versions\":[\"snapshot-exporter-v1.0.0\",\"bars-64-v1\",\""+tick_version+"\"],"+
         "\"model_input_hash\":null}";
   root+="}";
   return root;
}

// -----------------------------------------------------------------------------
// Snapshot construction and closed-file handoff
// -----------------------------------------------------------------------------
bool WriteSnapshotHandoff(const string snapshot_id,const string payload,
                          const datetime server_now)
{
   string payload_file=snapshot_id+".pending.json";
   string ready_file=snapshot_id+".ready.json";
   string payload_path=g_pending_dir+"\\"+payload_file;
   string ready_path=g_pending_dir+"\\"+ready_file;

   // Remove a partial ready marker left by a failed write attempt. The payload
   // remains cached in memory and is reused unchanged for this M15 interval.
   if(FileIsExist(ready_path,FILE_COMMON))
   {
      ResetLastError();
      if(!FileDelete(ready_path,FILE_COMMON))
      {
         PrintFormat("EXPORTER_READY_RETRY_DELETE_FAILED id=%s error=%d",
                     snapshot_id,GetLastError());
         return false;
      }
   }

   // A cached retry is the same immutable snapshot. Rewrite its pending
   // payload from memory instead of trusting a same-length existing file.
   if(FileIsExist(payload_path,FILE_COMMON))
   {
      ResetLastError();
      if(!FileDelete(payload_path,FILE_COMMON))
      {
         PrintFormat("EXPORTER_EXISTING_PAYLOAD_DELETE_FAILED id=%s error=%d",
                     snapshot_id,GetLastError());
         return false;
      }
   }

   long actual_payload_bytes=0;
   if(!WriteClosedUtf8File(payload_path,payload,actual_payload_bytes))
      return false;
   string manifest="{";
   manifest+="\"protocol_version\":"+JQ(HANDOFF_PROTOCOL_VERSION);
   manifest+=",\"status\":\"READY\"";
   manifest+=",\"snapshot_id\":"+JQ(snapshot_id);
   manifest+=",\"payload_file\":"+JQ(payload_file);
   manifest+=",\"payload_bytes\":"+JI(actual_payload_bytes);
   manifest+=",\"schema_version\":"+JQ(INPUT_SCHEMA_VERSION);
   manifest+=",\"exporter_version\":"+JQ(EXPORTER_VERSION);
   manifest+=",\"account_environment\":"+JQ(g_account_mode);
   manifest+=",\"server\":"+JQ(g_server);
   manifest+=",\"symbol\":\"XAUUSD\"";
   string payload_digest=Sha256Text(payload);
   if(StringLen(payload_digest)!=64)
   {
      PrintFormat("EXPORTER_PAYLOAD_HASH_FAILED id=%s",snapshot_id);
      return false;
   }
   manifest+=",\"contract_fingerprint\":"+JQ(g_spec_fingerprint);
   manifest+=",\"payload_sha256\":"+JQ(payload_digest);
   manifest+=",\"created_at\":"+JQ(IsoTime(server_now));
   manifest+="}";

   long manifest_bytes=0;
   if(!WriteClosedUtf8File(ready_path,manifest,manifest_bytes))
   {
      PrintFormat("EXPORTER_READY_MANIFEST_FAILED id=%s",snapshot_id);
      return false;
   }

   PrintFormat("SNAPSHOT_READY id=%s bytes=%I64d manifest_bytes=%I64d",
               snapshot_id,actual_payload_bytes,manifest_bytes);
   return true;
}

bool DeletePendingSnapshotFiles(const string snapshot_id)
{
   string payload_path=g_pending_dir+"\\"+snapshot_id+".pending.json";
   string ready_path=g_pending_dir+"\\"+snapshot_id+".ready.json";

   if(FileIsExist(ready_path,FILE_COMMON))
   {
      ResetLastError();
      if(!FileDelete(ready_path,FILE_COMMON))
      {
         PrintFormat("EXPORTER_ORPHAN_READY_DELETE_FAILED id=%s error=%d",
                     snapshot_id,GetLastError());
         return false;
      }
   }
   if(FileIsExist(payload_path,FILE_COMMON))
   {
      ResetLastError();
      if(!FileDelete(payload_path,FILE_COMMON))
      {
         PrintFormat("EXPORTER_ORPHAN_PAYLOAD_DELETE_FAILED id=%s error=%d",
                     snapshot_id,GetLastError());
         return false;
      }
   }
   return true;
}

bool RuntimeIdentityMatches()
{
   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
      return false;

   string company=AccountInfoString(ACCOUNT_COMPANY);
   string normalized_company=company;
   StringToUpper(normalized_company);
   StringReplace(normalized_company," ","");
   StringReplace(normalized_company,".","");
   StringReplace(normalized_company,"-","");
   StringReplace(normalized_company,"(","");
   StringReplace(normalized_company,")","");

   if(StringFind(normalized_company,"HFM")!=0)
      return false;
   if(AccountInfoString(ACCOUNT_SERVER)!=g_server)
      return false;
   if(AccountInfoString(ACCOUNT_CURRENCY)!=g_account_currency)
      return false;

   ENUM_ACCOUNT_TRADE_MODE current_mode=
      (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if(g_account_mode=="LIVE" && current_mode!=ACCOUNT_TRADE_MODE_REAL)
      return false;
   if(g_account_mode=="DEMO" && current_mode!=ACCOUNT_TRADE_MODE_DEMO)
      return false;

   if(!SymbolInfoInteger(InpSymbol,SYMBOL_SELECT))
      return false;

   return true;
}

bool BuildSnapshot(const datetime completed_m15_open)
{
   if(iTime(InpSymbol,PERIOD_M15,0)!=g_pending_m15_open ||
      iTime(InpSymbol,PERIOD_M15,1)!=completed_m15_open)
   {
      Print("SNAPSHOT_SKIP reason=M15_BOUNDARY_CHANGED_BEFORE_BUILD");
      return false;
   }

   string snapshot_id=MakeSnapshotId(completed_m15_open);
   if(g_cached_snapshot_id==snapshot_id &&
      StringLen(g_cached_snapshot_payload)>0)
   {
      if(!WriteSnapshotHandoff(g_cached_snapshot_id,
                               g_cached_snapshot_payload,
                               g_cached_snapshot_server_time))
         return false;
      PrintFormat("SNAPSHOT_COMPLETE id=%s m15_open=%s retry=handoff_only",
                  snapshot_id,ServerTime(completed_m15_open));
      g_cached_snapshot_id="";
      g_cached_snapshot_payload="";
      g_cached_snapshot_server_time=0;
      return true;
   }

   MqlTick preflight_tick;
   if(!SymbolInfoTick(InpSymbol,preflight_tick) ||
      preflight_tick.time<=0 || preflight_tick.bid<=0.0 ||
      preflight_tick.ask<preflight_tick.bid)
      return false;
   datetime preflight_server=TimeTradeServer();
   long preflight_age_ms=((long)preflight_server-(long)preflight_tick.time)*1000+999;
   if(preflight_server<=0 || preflight_age_ms<0 ||
      preflight_age_ms>(long)InpMaxQuoteAgeSeconds*1000)
   {
      PrintFormat("SNAPSHOT_SKIP reason=STALE_PREFLIGHT_QUOTE age_ms=%I64d",preflight_age_ms);
      return false;
   }

   long initial_offset=(long)preflight_server-(long)TimeGMT();
   g_copyrates_duration_us=0;
   g_copyrates_request_count=0;
   string bars_json[5];
   for(int i=0;i<5;i++)
   {
      if(!BuildBarSeriesJson(g_timeframes[i],bars_json[i],initial_offset))
      {
         PrintFormat("SNAPSHOT_SKIP reason=BAR_SERIES_NOT_READY timeframe=%s",
                     EnumToString(g_timeframes[i]));
         return false;
      }
   }

   MqlTick sample_ticks[];
   int sample_count=0;
   bool sample_failed=false;
   bool sample_capped=false;
   ulong copy_ticks_duration_us=0;

   if(InpTickSampleCount>0)
   {
      if(g_last_tick_sample_m15_open!=completed_m15_open)
      {
         g_last_tick_sample_m15_open=completed_m15_open;
         g_cached_sample_count=0;
         g_cached_sample_capped=false;
         g_cached_sample_failed=false;
         g_cached_copyticks_duration_us=0;
         ArrayResize(g_cached_sample_ticks,InpTickSampleCount);

         ulong started=GetMicrosecondCount();
         ResetLastError();
         int copied=CopyTicks(InpSymbol,g_cached_sample_ticks,COPY_TICKS_ALL,0,
                              (uint)InpTickSampleCount);
         int copy_error=GetLastError();
         g_cached_copyticks_duration_us=GetMicrosecondCount()-started;

         if(copied<0)
         {
            ArrayResize(g_cached_sample_ticks,0);
            g_cached_sample_failed=true;
            PrintFormat("SNAPSHOT_TICK_SAMPLE_FAILED error=%d duration_ms=%.3f",
                        copy_error,(double)g_cached_copyticks_duration_us/1000.0);
         }
         else
         {
            g_cached_sample_count=copied;
            g_cached_sample_capped=(copied>=InpTickSampleCount);
            ArrayResize(g_cached_sample_ticks,g_cached_sample_count);
            if(copy_error!=0) g_cached_sample_failed=true;
         }
      }

      sample_count=g_cached_sample_count;
      sample_capped=g_cached_sample_capped;
      sample_failed=g_cached_sample_failed;
      copy_ticks_duration_us=g_cached_copyticks_duration_us;
      ArrayResize(sample_ticks,sample_count);
      if(sample_count>0)
         ArrayCopy(sample_ticks,g_cached_sample_ticks,0,0,sample_count);
   }

   MqlTick quote_tick;
   ResetLastError();
   if(!SymbolInfoTick(InpSymbol,quote_tick))
   {
      PrintFormat("SNAPSHOT_SKIP reason=SYMBOL_INFO_TICK_ERROR error=%d",GetLastError());
      return false;
   }

   datetime server_now=TimeTradeServer();
   datetime gmt_now=TimeGMT();
   datetime local_now=TimeLocal();
   if(server_now<=0 || quote_tick.time<=0 || quote_tick.time_msc<=0 ||
      quote_tick.bid<=0.0 || quote_tick.ask<quote_tick.bid)
   {
      Print("SNAPSHOT_SKIP reason=INVALID_QUOTE_OR_CLOCK");
      return false;
   }

   long quote_age_ms=((long)server_now-(long)quote_tick.time)*1000+999;
   if(quote_age_ms<0 || quote_age_ms>(long)InpMaxQuoteAgeSeconds*1000)
   {
      PrintFormat("SNAPSHOT_SKIP reason=STALE_OR_FUTURE_QUOTE age_ms=%I64d",
                  quote_age_ms);
      return false;
   }

   string current_fingerprint=BuildSpecFingerprint(InpSymbol);
   if(StringLen(current_fingerprint)!=64 || current_fingerprint!=g_spec_fingerprint)
   {
      Print("SNAPSHOT_REFUSE reason=CONTRACT_FINGERPRINT_CHANGED");
      g_ready=false;
      return false;
   }

   double point=SymbolInfoDouble(InpSymbol,SYMBOL_POINT);
   double spread_price=quote_tick.ask-quote_tick.bid;
   if(point<=0.0 || spread_price<0.0)
   {
      Print("SNAPSHOT_SKIP reason=INVALID_SPREAD_OR_POINT");
      return false;
   }
   double spread_points=spread_price/point;

   if(iTime(InpSymbol,PERIOD_M15,0)!=g_pending_m15_open ||
      iTime(InpSymbol,PERIOD_M15,1)!=completed_m15_open)
   {
      Print("SNAPSHOT_SKIP reason=M15_BOUNDARY_CHANGED_DURING_BUILD");
      return false;
   }

   long final_offset=(long)server_now-(long)gmt_now;
   if(final_offset!=initial_offset)
   {
      Print("SNAPSHOT_SKIP reason=SERVER_GMT_OFFSET_CHANGED_DURING_BUILD");
      return false;
   }
   string payload=BuildSnapshotJson(snapshot_id,server_now,gmt_now,local_now,
      final_offset,quote_tick,quote_age_ms,spread_price,spread_points,bars_json,
      sample_ticks,sample_count,sample_capped,sample_failed,
      copy_ticks_duration_us);

   if(StringLen(payload)<=0 || StringLen(payload)>2000000)
   {
      Print("SNAPSHOT_SKIP reason=INVALID_PAYLOAD_SIZE");
      return false;
   }

   // Final publication fence: serialization itself must not cross a new M15
   // boundary, stale the captured quote or observe changed account/spec data.
   datetime publish_server=TimeTradeServer();
   if(publish_server<=0 ||
      iTime(InpSymbol,PERIOD_M15,0)!=g_pending_m15_open ||
      iTime(InpSymbol,PERIOD_M15,1)!=completed_m15_open)
   {
      Print("SNAPSHOT_SKIP reason=FINAL_M15_PUBLICATION_FENCE");
      return false;
   }

   long publish_quote_age_ms=
      ((long)publish_server-(long)quote_tick.time)*1000+999;
   if(publish_quote_age_ms<0 ||
      publish_quote_age_ms>(long)InpMaxQuoteAgeSeconds*1000)
   {
      PrintFormat("SNAPSHOT_SKIP reason=FINAL_QUOTE_AGE_FENCE age_ms=%I64d",
                  publish_quote_age_ms);
      return false;
   }

   long publish_offset=(long)publish_server-(long)TimeGMT();
   if(publish_offset!=final_offset)
   {
      Print("SNAPSHOT_SKIP reason=FINAL_SERVER_GMT_OFFSET_FENCE");
      return false;
   }

   if(BuildSpecFingerprint(InpSymbol)!=g_spec_fingerprint)
   {
      Print("SNAPSHOT_REFUSE reason=FINAL_CONTRACT_FINGERPRINT_CHANGED");
      g_ready=false;
      EventKillTimer();
      return false;
   }

   if(!RuntimeIdentityMatches())
   {
      Print("SNAPSHOT_REFUSE reason=FINAL_ACCOUNT_IDENTITY_CHANGED");
      g_ready=false;
      EventKillTimer();
      return false;
   }

   g_cached_snapshot_id=snapshot_id;
   g_cached_snapshot_payload=payload;
   g_cached_snapshot_server_time=server_now;
   if(!WriteSnapshotHandoff(snapshot_id,payload,server_now))
      return false;

   PrintFormat("SNAPSHOT_COMPLETE id=%s m15_open=%s bars_per_tf=%d ticks=%d",
               snapshot_id,ServerTime(completed_m15_open),
               InpBarsPerTimeframe,sample_count);
   g_cached_snapshot_id="";
   g_cached_snapshot_payload="";
   g_cached_snapshot_server_time=0;
   return true;
}

// -----------------------------------------------------------------------------
// Lifecycle. Timer cadence is intentionally low; no OnTick handler is used.
// -----------------------------------------------------------------------------
int OnInit()
{
   bool live_tuple=(InpExpectedAccountMode=="LIVE" &&
                    InpExpectedServer=="HFMarketsKE-Live2");
   bool demo_tuple=(InpExpectedAccountMode=="DEMO" &&
                    InpExpectedServer=="HFMarketsKE-Demo2");
   if(InpExpectedCompanyToken!="HFM" ||
      (!live_tuple && !demo_tuple) ||
      InpSymbol!="XAUUSD")
   {
      Print("REFUSED: use only HFM LIVE/HFMarketsKE-Live2 or DEMO/HFMarketsKE-Demo2 with exact XAUUSD.");
      return INIT_PARAMETERS_INCORRECT;
   }

   if(InpTimerSeconds!=5 || InpBarsPerTimeframe!=64 ||
      InpTickSampleCount<0 || InpTickSampleCount>64 ||
      InpMaxQuoteAgeSeconds!=30 ||
      InpMaxBuildAttempts<1 || InpMaxBuildAttempts>3)
   {
      Print("REFUSED: timer, bar count, tick cap, quote age or retry bounds are outside the approved contract.");
      return INIT_PARAMETERS_INCORRECT;
   }

   if(InpExpectedAccountMode=="LIVE" && InpTickSampleCount>0)
   {
      Print("REFUSED: CopyTicks sampling is DEMO-only; LIVE sampling must remain disabled.");
      return INIT_PARAMETERS_INCORRECT;
   }

   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("REFUSED: terminal is not connected.");
      return INIT_FAILED;
   }

   g_company=AccountInfoString(ACCOUNT_COMPANY);
   g_server=AccountInfoString(ACCOUNT_SERVER);
   g_account_currency=AccountInfoString(ACCOUNT_CURRENCY);

   string company_upper=g_company;
   StringToUpper(company_upper);
   StringReplace(company_upper," ","");
   StringReplace(company_upper,".","");
   StringReplace(company_upper,"-","");
   StringReplace(company_upper,"(","");
   StringReplace(company_upper,")","");
   if(StringFind(company_upper,"HFM")!=0 || g_server!=InpExpectedServer ||
      StringLen(g_account_currency)<3 || StringLen(g_account_currency)>8)
   {
      PrintFormat("REFUSED: company/server mismatch company=%s server=%s",
                  g_company,g_server);
      return INIT_FAILED;
   }

   ENUM_ACCOUNT_TRADE_MODE account_mode=
      (ENUM_ACCOUNT_TRADE_MODE)AccountInfoInteger(ACCOUNT_TRADE_MODE);
   if((InpExpectedAccountMode=="LIVE" && account_mode!=ACCOUNT_TRADE_MODE_REAL) ||
      (InpExpectedAccountMode=="DEMO" && account_mode!=ACCOUNT_TRADE_MODE_DEMO))
   {
      PrintFormat("REFUSED: expected %s account mode; observed=%s",
                  InpExpectedAccountMode,EnumToString(account_mode));
      return INIT_FAILED;
   }

   g_account_mode=InpExpectedAccountMode;
   g_schema_account_mode=(g_account_mode=="LIVE"?"real":"demo");

   if(!SymbolInfoInteger(InpSymbol,SYMBOL_SELECT))
   {
      Print("REFUSED: XAUUSD is not already selected in Market Watch. Exporter will not change selection.");
      return INIT_FAILED;
   }

   double contract_size=SymbolInfoDouble(InpSymbol,SYMBOL_TRADE_CONTRACT_SIZE);
   double tick_size=SymbolInfoDouble(InpSymbol,SYMBOL_TRADE_TICK_SIZE);
   double point=SymbolInfoDouble(InpSymbol,SYMBOL_POINT);
   if(contract_size<=0.0 || tick_size<=0.0 || point<=0.0)
   {
      Print("REFUSED: required contract size, tick size or point is unavailable.");
      return INIT_FAILED;
   }

   g_spec_fingerprint=BuildSpecFingerprint(InpSymbol);
   if(StringLen(g_spec_fingerprint)!=64)
   {
      Print("REFUSED: contract fingerprint could not be computed.");
      return INIT_FAILED;
   }

   g_run_id=MakeRunId();
   if(!EnsureOutputTree())
      return INIT_FAILED;

   g_last_seen_m15_open=iTime(InpSymbol,PERIOD_M15,0);
   if(g_last_seen_m15_open<=0)
   {
      Print("REFUSED: M15 history is not ready.");
      return INIT_FAILED;
   }

   if(!EventSetTimer(InpTimerSeconds))
   {
      PrintFormat("REFUSED: timer could not be started error=%d",GetLastError());
      return INIT_FAILED;
   }

   g_ready=true;
   PrintFormat("READ-ONLY SNAPSHOT EXPORTER READY run=%s environment=%s server=%s symbol=%s timer=%ds",
               g_run_id,g_account_mode,g_server,InpSymbol,InpTimerSeconds);
   Print("Exporter waits for the next completed M15 boundary; current collector files and settings are not accessed.");
   return INIT_SUCCEEDED;
}

void OnTimer()
{
   if(!g_ready) return;

   if(!TerminalInfoInteger(TERMINAL_CONNECTED))
   {
      Print("EXPORTER_WAIT reason=TERMINAL_DISCONNECTED");
      return;
   }

   if(!RuntimeIdentityMatches())
   {
      Print("EXPORTER_STOP reason=ACCOUNT_SERVER_MODE_OR_SYMBOL_SELECTION_CHANGED");
      g_ready=false;
      EventKillTimer();
      if(g_cached_snapshot_id!="" && g_pending_dir!="")
      {
         if(DeletePendingSnapshotFiles(g_cached_snapshot_id))
         {
            g_cached_snapshot_id="";
            g_cached_snapshot_payload="";
            g_cached_snapshot_server_time=0;
         }
      }
      return;
   }

   datetime current_m15_open=iTime(InpSymbol,PERIOD_M15,0);
   if(current_m15_open<=0) return;

   if(current_m15_open>g_last_seen_m15_open)
   {
      if(g_pending_m15_open>0)
      {
         if(g_cached_snapshot_id!="")
         {
            if(!DeletePendingSnapshotFiles(g_cached_snapshot_id))
               return;
            PrintFormat("SNAPSHOT_PENDING_HANDOFF_ABANDONED id=%s",
                        g_cached_snapshot_id);
            g_cached_snapshot_id="";
            g_cached_snapshot_payload="";
            g_cached_snapshot_server_time=0;
         }
         PrintFormat("SNAPSHOT_BOUNDARY_SUPERSEDED old=%s new=%s",
                     ServerTime(g_pending_m15_open),ServerTime(current_m15_open));
      }
      g_last_seen_m15_open=current_m15_open;
      g_pending_m15_open=current_m15_open;
      g_pending_attempts=0;
   }

   if(g_pending_m15_open<=0) return;

   datetime completed_m15=iTime(InpSymbol,PERIOD_M15,1);
   if(completed_m15<=0 || completed_m15>=g_pending_m15_open)
   {
      g_pending_attempts++;
      Print("SNAPSHOT_SKIP reason=PREVIOUS_M15_BAR_UNAVAILABLE");
      if(g_pending_attempts>=InpMaxBuildAttempts)
      {
         if(g_cached_snapshot_id!="" &&
            !DeletePendingSnapshotFiles(g_cached_snapshot_id))
            return;
         g_cached_snapshot_id="";
         g_cached_snapshot_payload="";
         g_cached_snapshot_server_time=0;
         PrintFormat("SNAPSHOT_ABANDONED m15_open=%s attempts=%d",
                     ServerTime(g_pending_m15_open),g_pending_attempts);
         g_pending_m15_open=0;
         g_pending_attempts=0;
      }
      return;
   }

   g_pending_attempts++;
   if(BuildSnapshot(completed_m15))
   {
      g_pending_m15_open=0;
      g_pending_attempts=0;
      return;
   }

   if(g_pending_attempts>=InpMaxBuildAttempts)
   {
      if(g_cached_snapshot_id!="" &&
         !DeletePendingSnapshotFiles(g_cached_snapshot_id))
         return;
      g_cached_snapshot_id="";
      g_cached_snapshot_payload="";
      g_cached_snapshot_server_time=0;
      PrintFormat("SNAPSHOT_ABANDONED m15_open=%s attempts=%d",
                  ServerTime(completed_m15),g_pending_attempts);
      g_pending_m15_open=0;
      g_pending_attempts=0;
   }
}

void OnDeinit(const int reason)
{
   EventKillTimer();
   if(g_cached_snapshot_id!="" && g_pending_dir!="")
   {
      if(DeletePendingSnapshotFiles(g_cached_snapshot_id))
         PrintFormat("SNAPSHOT_INCOMPLETE_HANDOFF_CLEANED id=%s",g_cached_snapshot_id);
   }
   PrintFormat("READ-ONLY SNAPSHOT EXPORTER STOPPED reason=%d",reason);
}
