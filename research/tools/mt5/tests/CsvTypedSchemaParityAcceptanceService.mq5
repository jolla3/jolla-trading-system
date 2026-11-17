#property strict
#property service
#property description "Typed FileWrite-to-string-array parity and append-edge acceptance for JollaCsvWriter.mqh."

#include "..\JollaCsvWriter.mqh"

const string TEST_ROOT="jolla_csv_typed_schema_parity_20261117";
const int BINARY_FLAGS=FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ;
const int LEGACY_FLAGS=FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ;

const long BIG_POSITIVE=9007199254740991;
const long BIG_NEGATIVE=-9007199254740123;

string BoolText(const bool value)
{
   return JollaCsvBoolText(value);
}

string RelativePath(const string name)
{
   return TEST_ROOT+"\\"+name;
}

bool OpenBinaryAppend(const string path,int &handle)
{
   ResetLastError();
   handle=FileOpen(path,BINARY_FLAGS);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=binary_open path=%s error=%d",path,GetLastError());
      return false;
   }

   if(FileGetInteger(handle,FILE_IS_COMMON)==0 ||
      FileGetInteger(handle,FILE_IS_BINARY)==0 ||
      FileGetInteger(handle,FILE_IS_READABLE)==0 ||
      FileGetInteger(handle,FILE_IS_WRITABLE)==0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=binary_flags path=%s",path);
      FileClose(handle);
      handle=INVALID_HANDLE;
      return false;
   }

   if(!FileSeek(handle,0,SEEK_END))
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=binary_seek path=%s error=%d",path,GetLastError());
      FileClose(handle);
      handle=INVALID_HANDLE;
      return false;
   }
   return true;
}

bool OpenLegacyAppend(const string path,int &handle)
{
   ResetLastError();
   handle=FileOpen(path,LEGACY_FLAGS,StringGetCharacter(",",0),CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=legacy_open path=%s error=%d",path,GetLastError());
      return false;
   }

   if(FileGetInteger(handle,FILE_IS_COMMON)==0 ||
      FileGetInteger(handle,FILE_IS_READABLE)==0 ||
      FileGetInteger(handle,FILE_IS_WRITABLE)==0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=legacy_flags path=%s",path);
      FileClose(handle);
      handle=INVALID_HANDLE;
      return false;
   }

   if(!FileSeek(handle,0,SEEK_END))
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=legacy_seek path=%s error=%d",path,GetLastError());
      FileClose(handle);
      handle=INVALID_HANDLE;
      return false;
   }
   return true;
}

bool BuildHeader(const string family,string &fields[])
{
   string raw="";
   if(family=="events")
      raw="capture_server_time_calculated|last_quote_server_time|capture_gmt_time|capture_local_time|calculated_server_minus_gmt_seconds|last_quote_lag_ms|clock_quality|poll_sequence|code|symbol|detail|run_id|batch_sequence|interval_start_msc|interval_end_msc";
   else if(family=="metrics")
      raw="run_id|poll_sequence|symbol|batch_sequence|requested_from_msc|requested_count|cursor_initialized_before|cursor_msc_before|cursor_occurrences_before|call_started_server_time_calculated|call_finished_server_time_calculated|call_started_gmt_time|call_finished_gmt_time|started_monotonic_us|finished_monotonic_us|duration_us|returned_count|copy_error|api_status|boundary_status|batch_capped|cursor_msc_after|cursor_occurrences_after|rows_persisted|outcome";
   else if(family=="manifest")
      raw="field|value";
   else if(family=="clock")
      raw="poll_sequence|server_time_calculated|last_quote_server_time|gmt_time|local_time|calculated_server_minus_gmt_seconds|last_quote_lag_ms|clock_quality|terminal_connected|terminal_trade_allowed";
   else if(family=="symbols")
      raw="observed_server_time_calculated|last_quote_server_time|reason|symbol|description|path|base_currency|profit_currency|margin_currency|digits|point|contract_size|tick_size|tick_value|tick_value_profit|tick_value_loss|volume_min|volume_max|volume_step|volume_limit|trade_calc_mode|trade_mode|execution_mode|filling_mode_flags|order_mode_flags|stops_level_points|freeze_level_points|swap_mode|swap_long|swap_short|bid|ask|quote_time_server|has_tick|spec_fingerprint";
   else if(family=="sessions")
      raw="symbol|session_type|day|session_index|from_seconds_after_midnight|to_seconds_after_midnight|from_hhmm|to_hhmm";
   else if(family=="quotes")
      raw="poll_sequence|symbol|capture_server_time_calculated|last_quote_server_time|capture_gmt_time|capture_local_time|calculated_server_minus_gmt_seconds|last_quote_lag_ms|clock_quality|tick_time_server|tick_time_msc_server|quote_age_calculated_ms|bid|ask|spread_price|last|volume|volume_real|tick_flags|status";
   else if(family=="ticks")
      raw="symbol|run_id|batch_sequence|tick_sequence|tick_time_server|tick_time_msc_server|receive_server_time_calculated|last_quote_server_time|receive_gmt_time|receive_local_time|calculated_server_minus_gmt_seconds|last_quote_lag_ms|clock_quality|tick_age_calculated_server_ms|flags|bid|ask|last|volume|volume_real|boundary_status|copy_error|batch_returned_count|batch_fresh_count|batch_capped";
   else if(family=="bars")
      raw="symbol|timeframe|bar_open_server_time|open|high|low|close|tick_volume|real_volume|spread_points|is_completed|is_historical_seed";
   else if(family=="forming")
      raw="symbol|timeframe|bar_open_server_time|sampled_server_time_calculated|last_quote_server_time|open|high|low|close|tick_volume|real_volume|spread_points|status";
   else
      return false;

   return (StringSplit(raw,StringGetCharacter("|",0),fields)>0);
}

bool BuildTypedFields(const string family,string &fields[])
{
   if(family=="events")
   {
      ArrayResize(fields,15);
      fields[0]="2026.11.17 16:10:00";
      fields[1]="2026.11.17 16:10:00";
      fields[2]="2026.11.17 13:10:00";
      fields[3]="2026.11.17 19:10:00";
      fields[4]=JollaCsvLongText(10800);
      fields[5]=JollaCsvLongText(BIG_NEGATIVE);
      fields[6]="calculated_only";
      fields[7]=JollaCsvLongText(101);
      fields[8]="CSV_TYPED_EVENT";
      fields[9]="XAUUSD";
      fields[10]="History synchronization pending; retry scheduled";
      fields[11]="CSV_TYPED_RUN_001";
      fields[12]=JollaCsvLongText(7000000001);
      fields[13]=JollaCsvLongText(1794920000000);
      fields[14]=JollaCsvLongText(1794920000123);
   }
   else if(family=="metrics")
   {
      ArrayResize(fields,25);
      fields[0]="CSV_TYPED_RUN_001";
      fields[1]=JollaCsvLongText(101);
      fields[2]="XAUUSD";
      fields[3]=JollaCsvLongText(707);
      fields[4]=JollaCsvLongText(1794920000000);
      fields[5]=JollaCsvLongText(20000);
      fields[6]=BoolText(true);
      fields[7]=JollaCsvLongText(1794920000000);
      fields[8]=JollaCsvLongText(2);
      fields[9]="2026.11.17 16:10:00";
      fields[10]="2026.11.17 16:10:01";
      fields[11]="2026.11.17 13:10:00";
      fields[12]="2026.11.17 13:10:01";
      fields[13]=JollaCsvLongText(BIG_POSITIVE);
      fields[14]=JollaCsvLongText(BIG_POSITIVE+1234);
      fields[15]=JollaCsvLongText(1234);
      fields[16]=JollaCsvLongText(3);
      fields[17]=JollaCsvLongText(0);
      fields[18]="OK";
      fields[19]="VERIFIED";
      fields[20]=BoolText(false);
      fields[21]=JollaCsvLongText(1794920001000);
      fields[22]=JollaCsvLongText(2);
      fields[23]=JollaCsvLongText(3);
      fields[24]="OK";
   }
   else if(family=="manifest")
   {
      ArrayResize(fields,2);
      fields[0]="collector_version";
      fields[1]="1.05";
   }
   else if(family=="clock")
   {
      ArrayResize(fields,10);
      fields[0]=JollaCsvLongText(101);
      fields[1]="2026.11.17 16:10:00";
      fields[2]="2026.11.17 16:10:01";
      fields[3]="2026.11.17 13:10:00";
      fields[4]="2026.11.17 19:10:00";
      fields[5]=JollaCsvLongText(10800);
      fields[6]=JollaCsvLongText(-1250);
      fields[7]="fresh_quote_crosscheck";
      fields[8]=BoolText(true);
      fields[9]=BoolText(false);
   }
   else if(family=="symbols")
   {
      ArrayResize(fields,35);
      fields[0]="2026.11.17 16:10:00";
      fields[1]="2026.11.17 16:10:01";
      fields[2]="SPECIFICATION_CHANGED";
      fields[3]="XAUUSD";
      fields[4]="Gold spot contract";
      fields[5]="Metals\\Gold\\Spot";
      fields[6]="XAU";
      fields[7]="USD";
      fields[8]="USD";
      fields[9]=JollaCsvLongText(2);
      fields[10]="0.0100000000";
      fields[11]="100.0000000000";
      fields[12]="0.0100000000";
      fields[13]="1.0000000000";
      fields[14]="1.0000000000";
      fields[15]="1.0000000000";
      fields[16]="0.01000000";
      fields[17]="100.00000000";
      fields[18]="0.01000000";
      fields[19]="0.00000000";
      fields[20]="SYMBOL_CALC_MODE_CFD";
      fields[21]="SYMBOL_TRADE_MODE_FULL";
      fields[22]="SYMBOL_TRADE_EXECUTION_MARKET";
      fields[23]=JollaCsvLongText(3);
      fields[24]=JollaCsvLongText(127);
      fields[25]=JollaCsvLongText(25);
      fields[26]=JollaCsvLongText(10);
      fields[27]="SYMBOL_SWAP_MODE_POINTS";
      fields[28]="0.00000000";
      fields[29]="0.00000000";
      fields[30]="";
      fields[31]="";
      fields[32]="";
      fields[33]=BoolText(false);
      fields[34]="0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF";
   }
   else if(family=="sessions")
   {
      ArrayResize(fields,8);
      fields[0]="XAUUSD";
      fields[1]="QUOTE";
      fields[2]="TUESDAY";
      fields[3]=JollaCsvLongText(7);
      fields[4]=JollaCsvLongText(3600);
      fields[5]=JollaCsvLongText(86399);
      fields[6]="01:00";
      fields[7]="23:59";
   }
   else if(family=="quotes")
   {
      ArrayResize(fields,20);
      fields[0]=JollaCsvLongText(101);
      fields[1]="XAUUSD";
      fields[2]="2026.11.17 16:10:00";
      fields[3]="2026.11.17 16:10:01";
      fields[4]="2026.11.17 13:10:00";
      fields[5]="2026.11.17 19:10:00";
      fields[6]=JollaCsvLongText(10800);
      fields[7]=JollaCsvLongText(-1250);
      fields[8]="calculated_only";
      fields[9]="";
      fields[10]=JollaCsvLongText(0);
      fields[11]=JollaCsvLongText(-1);
      fields[12]="";
      fields[13]="";
      fields[14]="";
      fields[15]="";
      fields[16]=JollaCsvLongText(0);
      fields[17]="";
      fields[18]=JollaCsvLongText(0);
      fields[19]="missing";
   }
   else if(family=="ticks")
   {
      ArrayResize(fields,25);
      fields[0]="XAUUSD";
      fields[1]="CSV_TYPED_RUN_001";
      fields[2]=JollaCsvLongText(707);
      fields[3]=JollaCsvLongText(BIG_POSITIVE);
      fields[4]="2026.11.17 16:09:59";
      fields[5]=JollaCsvLongText(1794920000123);
      fields[6]="2026.11.17 16:10:00";
      fields[7]="2026.11.17 16:10:01";
      fields[8]="2026.11.17 13:10:00";
      fields[9]="2026.11.17 19:10:00";
      fields[10]=JollaCsvLongText(10800);
      fields[11]=JollaCsvLongText(-1250);
      fields[12]="fresh_quote_crosscheck";
      fields[13]=JollaCsvLongText(-1000);
      fields[14]=JollaCsvLongText(1030);
      fields[15]="3856.17";
      fields[16]="3856.58";
      fields[17]="0.00";
      fields[18]=JollaCsvLongText(0);
      fields[19]="0.00000000";
      fields[20]="VERIFIED";
      fields[21]=JollaCsvLongText(0);
      fields[22]=JollaCsvLongText(3);
      fields[23]=JollaCsvLongText(2);
      fields[24]=BoolText(false);
   }
   else if(family=="bars")
   {
      ArrayResize(fields,12);
      fields[0]="XAUUSD";
      fields[1]="M1";
      fields[2]="2026.11.17 16:09:00";
      fields[3]="3855.000";
      fields[4]="3856.500";
      fields[5]="3854.500";
      fields[6]="3856.250";
      fields[7]=JollaCsvLongText(BIG_POSITIVE);
      fields[8]=JollaCsvLongText(0);
      fields[9]=JollaCsvLongText(35);
      fields[10]=BoolText(true);
      fields[11]=BoolText(false);
   }
   else if(family=="forming")
   {
      ArrayResize(fields,13);
      fields[0]="XAUUSD";
      fields[1]="M1";
      fields[2]="2026.11.17 16:10:00";
      fields[3]="2026.11.17 16:10:01";
      fields[4]="2026.11.17 16:10:01";
      fields[5]="3855.500";
      fields[6]="3856.500";
      fields[7]="3855.250";
      fields[8]="3856.250";
      fields[9]=JollaCsvLongText(1234567890123);
      fields[10]=JollaCsvLongText(0);
      fields[11]=JollaCsvLongText(35);
      fields[12]="forming_sample";
   }
   else
      return false;

   return true;
}

bool WriteLegacyStrings(const int handle,const string &f[])
{
   uint written=0;
   int n=ArraySize(f);
   switch(n)
   {
      case 2: written=FileWrite(handle,f[0],f[1]); break;
      case 3: written=FileWrite(handle,f[0],f[1],f[2]); break;
      case 8: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7]); break;
      case 10: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9]); break;
      case 12: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11]); break;
      case 13: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11],f[12]); break;
      case 15: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11],f[12],f[13],f[14]); break;
      case 20: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11],f[12],f[13],f[14],f[15],f[16],f[17],f[18],f[19]); break;
      case 25: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11],f[12],f[13],f[14],f[15],f[16],f[17],f[18],f[19],f[20],f[21],f[22],f[23],f[24]); break;
      case 35: written=FileWrite(handle,f[0],f[1],f[2],f[3],f[4],f[5],f[6],f[7],f[8],f[9],f[10],f[11],f[12],f[13],f[14],f[15],f[16],f[17],f[18],f[19],f[20],f[21],f[22],f[23],f[24],f[25],f[26],f[27],f[28],f[29],f[30],f[31],f[32],f[33],f[34]); break;
      default: return false;
   }
   return (written>0);
}

bool WriteLegacyTypedRow(const int handle,const string family)
{
   uint written=0;
   long big_positive=BIG_POSITIVE;
   long big_negative=BIG_NEGATIVE;
   if(family=="events")
   {
      long offset=10800,lag=big_negative,poll=101,batch=7000000001;
      long start_msc=1794920000000,end_msc=1794920000123;
      written=FileWrite(handle,"2026.11.17 16:10:00","2026.11.17 16:10:00",
         "2026.11.17 13:10:00","2026.11.17 19:10:00",offset,lag,
         "calculated_only",poll,"CSV_TYPED_EVENT","XAUUSD",
         "History synchronization pending; retry scheduled","CSV_TYPED_RUN_001",
         batch,start_msc,end_msc);
   }
   else if(family=="metrics")
   {
      long poll=101,cursor_before=1794920000000,cursor_after=1794920001000;
      int batch=707,requested_count=20000,occurrences=2;
      int returned=3,error=0,rows=3;
      bool cursor_initialized=true,capped=false;
      ulong requested_from_msc=1794920000000;
      ulong call_started_us=(ulong)big_positive;
      ulong call_finished_us=(ulong)(big_positive+1234);
      long started=(long)call_started_us,finished=(long)call_finished_us,duration=1234;
      written=FileWrite(handle,"CSV_TYPED_RUN_001",poll,"XAUUSD",batch,
         (long)requested_from_msc,requested_count,cursor_initialized,cursor_before,occurrences,
         "2026.11.17 16:10:00","2026.11.17 16:10:01",
         "2026.11.17 13:10:00","2026.11.17 13:10:01",
         started,finished,duration,returned,error,"OK","VERIFIED",capped,
         cursor_after,occurrences,rows,"OK");
   }
   else if(family=="manifest")
      written=FileWrite(handle,"collector_version","1.05");
   else if(family=="clock")
   {
      long poll=101,offset=10800,lag=-1250;
      bool connected=true,trade_allowed=false;
      written=FileWrite(handle,poll,"2026.11.17 16:10:00","2026.11.17 16:10:01",
         "2026.11.17 13:10:00","2026.11.17 19:10:00",offset,lag,
         "fresh_quote_crosscheck",connected,trade_allowed);
   }
   else if(family=="symbols")
   {
      long digits=2,filling=3,orders=127,stops=25,freeze=10;
      bool has_tick=false;
      written=FileWrite(handle,"2026.11.17 16:10:00","2026.11.17 16:10:01",
         "SPECIFICATION_CHANGED","XAUUSD","Gold spot contract","Metals\\Gold\\Spot",
         "XAU","USD","USD",digits,"0.0100000000","100.0000000000",
         "0.0100000000","1.0000000000","1.0000000000","1.0000000000",
         "0.01000000","100.00000000","0.01000000","0.00000000",
         "SYMBOL_CALC_MODE_CFD","SYMBOL_TRADE_MODE_FULL","SYMBOL_TRADE_EXECUTION_MARKET",
         filling,orders,stops,freeze,"SYMBOL_SWAP_MODE_POINTS","0.00000000",
         "0.00000000","","","",has_tick,
         "0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF");
   }
   else if(family=="sessions")
   {
      long index=7,from_seconds=3600,to_seconds=86399;
      written=FileWrite(handle,"XAUUSD","QUOTE","TUESDAY",index,from_seconds,to_seconds,"01:00","23:59");
   }
   else if(family=="quotes")
   {
      long poll=101,offset=10800,lag=-1250,tick_msc=0,age=-1;
      long volume=0,flags=0;
      written=FileWrite(handle,poll,"XAUUSD","2026.11.17 16:10:00",
         "2026.11.17 16:10:01","2026.11.17 13:10:00","2026.11.17 19:10:00",
         offset,lag,"calculated_only","",tick_msc,age,
         "","","","",volume,"",flags,"missing");
   }
   else if(family=="ticks")
   {
      int batch=707,copy_error=0,returned=3,fresh=2;
      long sequence=big_positive,tick_msc=1794920000123;
      long offset=10800,lag=-1250,age=-1000,flags=1030,volume=0;
      bool capped=false;
      written=FileWrite(handle,"XAUUSD","CSV_TYPED_RUN_001",batch,sequence,
         "2026.11.17 16:09:59",tick_msc,"2026.11.17 16:10:00",
         "2026.11.17 16:10:01","2026.11.17 13:10:00","2026.11.17 19:10:00",
         offset,lag,"fresh_quote_crosscheck",age,flags,
         "3856.17","3856.58","0.00",volume,"0.00000000","VERIFIED",
         copy_error,returned,fresh,capped);
   }
   else if(family=="bars")
   {
      long tick_volume=big_positive,real_volume=0,spread=35;
      bool completed=true,seed=false;
      written=FileWrite(handle,"XAUUSD","M1","2026.11.17 16:09:00",
         "3855.000","3856.500","3854.500","3856.250",
         tick_volume,real_volume,spread,completed,seed);
   }
   else if(family=="forming")
   {
      long tick_volume=1234567890123,real_volume=0,spread=35;
      written=FileWrite(handle,"XAUUSD","M1","2026.11.17 16:10:00",
         "2026.11.17 16:10:01","2026.11.17 16:10:01",
         "3855.500","3856.500","3855.250","3856.250",
         tick_volume,real_volume,spread,"forming_sample");
   }
   else
      return false;

   return (written>0);
}

bool WriteTypedFamilyPair(const string family)
{
   string header[],fields[];
   if(!BuildHeader(family,header) || !BuildTypedFields(family,fields))
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=build family=%s",family);
      return false;
   }
   if(ArraySize(header)!=ArraySize(fields))
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=width family=%s header=%d row=%d",
         family,ArraySize(header),ArraySize(fields));
      return false;
   }

   string legacy_path=RelativePath("typed_"+family+"_legacy.csv");
   string binary_path=RelativePath("typed_"+family+"_binary.csv");
   int legacy=INVALID_HANDLE,binary=INVALID_HANDLE;
   if(!OpenLegacyAppend(legacy_path,legacy)) return false;
   if(!OpenBinaryAppend(binary_path,binary))
   {
      FileClose(legacy);
      return false;
   }

   bool legacy_ok=true,binary_ok=true;
   if(FileSize(legacy)<=3)
      legacy_ok=WriteLegacyStrings(legacy,header);
   if(FileSize(binary)<=3)
      binary_ok=JollaCsvWriteRow(binary,header);

   if(legacy_ok)
      legacy_ok=WriteLegacyTypedRow(legacy,family);
   if(binary_ok)
      binary_ok=JollaCsvWriteRow(binary,fields);

   // sessions.csv has two production data-row branches: QUOTE and TRADE.
   if(family=="sessions")
   {
      string second_session[8]={
         "XAUUSD","TRADE","WEDNESDAY","9","0","86399","00:00","23:59"
      };
      long trade_index=9,trade_from=0,trade_to=86399;
      uint legacy_second=0;
      bool binary_second=false;
      if(legacy_ok)
         legacy_second=FileWrite(legacy,"XAUUSD","TRADE","WEDNESDAY",
                                 trade_index,trade_from,trade_to,"00:00","23:59");
      if(binary_ok)
         binary_second=JollaCsvWriteRow(binary,second_session);
      legacy_ok=legacy_ok && (legacy_second>0);
      binary_ok=binary_ok && binary_second;
   }

   FileFlush(legacy);
   FileFlush(binary);
   ulong legacy_size=FileSize(legacy);
   ulong binary_size=FileSize(binary);
   FileClose(legacy);
   FileClose(binary);

   if(!legacy_ok || !binary_ok || legacy_size==0 || binary_size==0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=family_write family=%s legacy=%s binary=%s sizes=%I64u/%I64u error=%d",
         family,legacy_ok?"ok":"fail",binary_ok?"ok":"fail",legacy_size,binary_size,GetLastError());
      return false;
   }

   PrintFormat("CSV_TYPED_FAMILY=WRITTEN family=%s columns=%d bytes=%I64u/%I64u",
      family,ArraySize(header),legacy_size,binary_size);
   return true;
}

bool WriteSpecialBinaryFile(const string family,const string filename,
                            const int field_index,const string special_value)
{
   string header[],fields[];
   if(!BuildHeader(family,header) || !BuildTypedFields(family,fields))
      return false;
   if(field_index<0 || field_index>=ArraySize(fields))
      return false;
   fields[field_index]=special_value;

   string path=RelativePath(filename);
   int handle=INVALID_HANDLE;
   if(!OpenBinaryAppend(path,handle))
      return false;

   bool ok=true;
   if(FileSize(handle)<=3)
      ok=JollaCsvWriteRow(handle,header);
   if(ok)
      ok=JollaCsvWriteRow(handle,fields);
   FileFlush(handle);
   ulong size=FileSize(handle);
   FileClose(handle);
   if(!ok || size==0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=special_write file=%s error=%d",filename,GetLastError());
      return false;
   }
   return true;
}

bool WriteEmptyFileCreation(const string &manifest_header[],const string &manifest_row[])
{
   string path=RelativePath("empty_file_created_then_written.csv");
   int handle=INVALID_HANDLE;
   if(!OpenBinaryAppend(path,handle))
      return false;
   ulong initial_size=FileSize(handle);
   FileFlush(handle);
   FileClose(handle);
   if(initial_size!=0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=empty_initial_size actual=%I64u",initial_size);
      return false;
   }

   if(!OpenBinaryAppend(path,handle))
      return false;
   ulong reopened_size=FileSize(handle);
   bool ok=(reopened_size<=3);
   if(ok) ok=JollaCsvWriteRow(handle,manifest_header);
   if(ok) ok=JollaCsvWriteRow(handle,manifest_row);
   FileFlush(handle);
   ulong final_size=FileSize(handle);
   FileClose(handle);
   if(!ok || reopened_size!=0 || final_size==0)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=empty_append before=%I64u after=%I64u",reopened_size,final_size);
      return false;
   }

   PrintFormat("CSV_TYPED_EMPTY_FILE=PASS initial_bytes=0 final_bytes=%I64u",final_size);
   return true;
}

bool WriteBomOnlyAppend(const string &manifest_header[],const string &manifest_row[])
{
   string path=RelativePath("bom_only_file_appended.csv");
   int handle=INVALID_HANDLE;
   if(!OpenBinaryAppend(path,handle))
      return false;

   uchar bom[3]={0xEF,0xBB,0xBF};
   uint bom_written=FileWriteArray(handle,bom,0,3);
   FileFlush(handle);
   FileClose(handle);
   if(bom_written!=3)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=bom_seed bytes=%u",bom_written);
      return false;
   }

   if(!OpenBinaryAppend(path,handle))
      return false;
   ulong prefix_size=FileSize(handle);
   bool ok=(prefix_size==3 && prefix_size<=3);
   if(ok) ok=JollaCsvWriteRow(handle,manifest_header);
   if(ok) ok=JollaCsvWriteRow(handle,manifest_row);
   FileFlush(handle);
   ulong final_size=FileSize(handle);
   FileClose(handle);
   if(!ok || prefix_size!=3 || final_size<=prefix_size)
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=bom_append prefix=%I64u final=%I64u",prefix_size,final_size);
      return false;
   }

   PrintFormat("CSV_TYPED_BOM_ONLY=PASS prefix_bytes=3 final_bytes=%I64u",final_size);
   return true;
}

bool WriteLegacyPrefixThenBinaryAppend()
{
   string path=RelativePath("legacy_prefix_binary_append.csv");
   string header[3]={"id","value","source"};
   string row[3]={"legacy-1","plain-value","legacy"};
   string appended[3]={"binary-2","new, \"quoted\"\r\nline café — preserved","binary"};

   int legacy=INVALID_HANDLE;
   if(!OpenLegacyAppend(path,legacy))
      return false;
   bool ok=WriteLegacyStrings(legacy,header);
   if(ok) ok=WriteLegacyStrings(legacy,row);
   FileFlush(legacy);
   ulong prefix_bytes=FileSize(legacy);
   FileClose(legacy);
   if(!ok || prefix_bytes==0)
      return false;

   int binary=INVALID_HANDLE;
   if(!OpenBinaryAppend(path,binary))
      return false;
   ulong reopened=FileSize(binary);
   if(reopened!=prefix_bytes)
   {
      FileClose(binary);
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=legacy_prefix_size before=%I64u after=%I64u",prefix_bytes,reopened);
      return false;
   }
   ok=JollaCsvWriteRow(binary,appended);
   FileFlush(binary);
   ulong final_size=FileSize(binary);
   FileClose(binary);
   if(!ok || final_size<=prefix_bytes)
      return false;

   PrintFormat("CSV_TYPED_LEGACY_PREFIX=PASS prefix_bytes=%I64u final_bytes=%I64u",
      prefix_bytes,final_size);
   return true;
}

void OnStart()
{
   PrintFormat("CSV_TYPED_START root=%s",TEST_ROOT);
   PrintFormat("CSV_TYPED_COMMON_ROOT=%s",TerminalInfoString(TERMINAL_COMMONDATA_PATH));

   if(!FolderCreate(TEST_ROOT,FILE_COMMON))
   {
      PrintFormat("CSV_TYPED_STATUS=FAIL stage=folder_create root=%s error=%d",TEST_ROOT,GetLastError());
      return;
   }

   string families[10]={"events","metrics","manifest","clock","symbols",
                        "sessions","quotes","ticks","bars","forming"};
   bool ok=true;
   for(int i=0;i<ArraySize(families) && ok;i++)
      ok=WriteTypedFamilyPair(families[i]);

   string special_event="detail comma, quote \"CSV\"; CR\rLF\nUnicode café — end";
   string special_manifest="value comma, quote \"tag\"\r\nUnicode café — preserved";
   string special_description="Gold, \"Premium\"\r\nSpot café — XAU";
   string special_path="Metals\\Gold, Spot/XAU";

   if(ok) ok=WriteSpecialBinaryFile("events","special_events.csv",10,special_event);
   if(ok) ok=WriteSpecialBinaryFile("manifest","special_manifest.csv",1,special_manifest);

   string symbols_header[],symbols_row[];
   if(ok)
   {
      ok=BuildHeader("symbols",symbols_header) && BuildTypedFields("symbols",symbols_row);
      if(ok)
      {
         symbols_row[2]="SPECIFICATION_CHANGED,REASON";
         symbols_row[4]=special_description;
         symbols_row[5]=special_path;
         string symbols_path=RelativePath("special_symbols.csv");
         int h=INVALID_HANDLE;
         ok=OpenBinaryAppend(symbols_path,h);
         if(ok)
         {
            ok=JollaCsvWriteRow(h,symbols_header);
            if(ok) ok=JollaCsvWriteRow(h,symbols_row);
            FileFlush(h);
            FileClose(h);
         }
      }
   }

   string manifest_header[],manifest_row[];
   if(ok)
   {
      ok=BuildHeader("manifest",manifest_header) && BuildTypedFields("manifest",manifest_row);
      if(ok) ok=WriteEmptyFileCreation(manifest_header,manifest_row);
      if(ok) ok=WriteBomOnlyAppend(manifest_header,manifest_row);
   }
   if(ok) ok=WriteLegacyPrefixThenBinaryAppend();

   string nul_row[2]={"key","bad"+ShortToString(0)+"value"};
   string serialized="";
   if(ok && JollaCsvSerializeRow(nul_row,serialized))
   {
      Print("CSV_TYPED_STATUS=FAIL stage=nul_rejection");
      ok=false;
   }
   if(ok)
      Print("CSV_TYPED_NUL_REJECTION=PASS");

   if(ok)
   {
      Print("CSV_TYPED_STATUS=WRITE_PASS");
      PrintFormat("CSV_TYPED_TEST_SUBDIR=%s",TEST_ROOT);
   }
   else
      Print("CSV_TYPED_STATUS=FAIL");
}
