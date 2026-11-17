#property strict
#property service
#property description "Offline per-schema and FILE_COMMON append acceptance service for JollaCsvWriter.mqh."

#include "..\JollaCsvWriter.mqh"

const string TEST_ROOT="jolla_csv_serializer_schema_acceptance_20261117";
const int COMMON_APPEND_FLAGS=FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ;

bool RemoveOwnedFile(const string relative_path)
{
   if(!FileIsExist(relative_path,FILE_COMMON))
      return true;

   if(!FileDelete(relative_path,FILE_COMMON))
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=delete path=%s error=%d",
                  relative_path,GetLastError());
      return false;
   }

   if(FileIsExist(relative_path,FILE_COMMON))
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=delete_verify path=%s",
                  relative_path);
      return false;
   }
   return true;
}

int OpenCommonAppend(const string relative_path)
{
   ResetLastError();
   int handle=FileOpen(relative_path,COMMON_APPEND_FLAGS);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=open path=%s error=%d",
                  relative_path,GetLastError());
      return INVALID_HANDLE;
   }

   if(FileGetInteger(handle,FILE_IS_COMMON)==0 ||
      FileGetInteger(handle,FILE_IS_BINARY)==0 ||
      FileGetInteger(handle,FILE_IS_READABLE)==0 ||
      FileGetInteger(handle,FILE_IS_WRITABLE)==0)
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=flags path=%s",relative_path);
      FileClose(handle);
      return INVALID_HANDLE;
   }

   if(!FileSeek(handle,0,SEEK_END))
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=seek path=%s error=%d",
                  relative_path,GetLastError());
      FileClose(handle);
      return INVALID_HANDLE;
   }
   return handle;
}

bool WriteSchemaFile(const string file_name,
                     const string &header[],
                     const string &first_row[],
                     const string &second_row[])
{
   if(ArraySize(header)<=0 ||
      ArraySize(header)!=ArraySize(first_row) ||
      ArraySize(header)!=ArraySize(second_row))
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=width file=%s header=%d row1=%d row2=%d",
                  file_name,ArraySize(header),ArraySize(first_row),ArraySize(second_row));
      return false;
   }

   string relative_path=TEST_ROOT+"\\"+file_name;
   if(!RemoveOwnedFile(relative_path))
      return false;

   // First open: create the file, then write the exact schema header and row 1.
   int handle=OpenCommonAppend(relative_path);
   if(handle==INVALID_HANDLE)
      return false;

   bool ok=JollaCsvWriteRow(handle,header);
   ok=ok && JollaCsvWriteRow(handle,first_row);
   FileFlush(handle);
   ulong first_size=FileSize(handle);
   FileClose(handle);

   if(!ok || first_size==0)
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=first_write file=%s error=%d",
                  file_name,GetLastError());
      return false;
   }

   // Second open: the existing prefix must remain intact. OpenCommonAppend seeks
   // to EOF after opening with FILE_READ|FILE_WRITE rather than truncating it.
   handle=OpenCommonAppend(relative_path);
   if(handle==INVALID_HANDLE)
      return false;

   ulong reopened_size=FileSize(handle);
   if(reopened_size!=first_size)
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=reopen_size file=%s before=%I64u after=%I64u",
                  file_name,first_size,reopened_size);
      FileClose(handle);
      return false;
   }

   ok=JollaCsvWriteRow(handle,second_row);
   FileFlush(handle);
   ulong final_size=FileSize(handle);
   FileClose(handle);

   if(!ok || final_size<=first_size)
   {
      PrintFormat("CSV_SCHEMA_APPEND_STATUS=FAIL stage=second_write file=%s before=%I64u after=%I64u error=%d",
                  file_name,first_size,final_size,GetLastError());
      return false;
   }

   PrintFormat("CSV_SCHEMA_APPEND_FILE=PASS file=%s columns=%d prefix_bytes=%I64u final_bytes=%I64u",
               file_name,ArraySize(header),first_size,final_size);
   return true;
}

bool WriteLegacyPrefixThenBinaryAppend()
{
   string relative_path=TEST_ROOT+"\\legacy_to_binary_append.csv";
   if(!RemoveOwnedFile(relative_path))
      return false;

   int legacy=FileOpen(relative_path,
                       FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ,
                       StringGetCharacter(",",0),CP_UTF8);
   if(legacy==INVALID_HANDLE)
   {
      PrintFormat("CSV_LEGACY_APPEND_STATUS=FAIL stage=legacy_open error=%d",GetLastError());
      return false;
   }
   if(!FileSeek(legacy,0,SEEK_END))
   {
      PrintFormat("CSV_LEGACY_APPEND_STATUS=FAIL stage=legacy_seek error=%d",GetLastError());
      FileClose(legacy);
      return false;
   }

   uint header_written=FileWrite(legacy,"id","value","source");
   uint row_written=FileWrite(legacy,"legacy-1","plain-value","legacy");
   FileFlush(legacy);
   ulong legacy_prefix_bytes=FileSize(legacy);
   FileClose(legacy);

   if(header_written==0 || row_written==0 || legacy_prefix_bytes==0)
   {
      PrintFormat("CSV_LEGACY_APPEND_STATUS=FAIL stage=legacy_write error=%d",GetLastError());
      return false;
   }

   int binary=OpenCommonAppend(relative_path);
   if(binary==INVALID_HANDLE)
      return false;

   ulong reopened_bytes=FileSize(binary);
   if(reopened_bytes!=legacy_prefix_bytes)
   {
      PrintFormat("CSV_LEGACY_APPEND_STATUS=FAIL stage=prefix_size before=%I64u after=%I64u",
                  legacy_prefix_bytes,reopened_bytes);
      FileClose(binary);
      return false;
   }

   string appended[3];
   appended[0]="binary-2";
   appended[1]="new, \"quoted\"\r\nline café — preserved";
   appended[2]="binary";
   bool ok=JollaCsvWriteRow(binary,appended);
   FileFlush(binary);
   ulong final_bytes=FileSize(binary);
   FileClose(binary);

   if(!ok || final_bytes<=legacy_prefix_bytes)
   {
      PrintFormat("CSV_LEGACY_APPEND_STATUS=FAIL stage=binary_append before=%I64u after=%I64u error=%d",
                  legacy_prefix_bytes,final_bytes,GetLastError());
      return false;
   }

   PrintFormat("CSV_LEGACY_TO_BINARY_APPEND=WRITTEN prefix_bytes=%I64u final_bytes=%I64u",
               legacy_prefix_bytes,final_bytes);
   return true;
}

void OnStart()
{
   PrintFormat("CSV_SCHEMA_COMMON_ROOT=%s\\Files",
               TerminalInfoString(TERMINAL_COMMONDATA_PATH));
   PrintFormat("CSV_SCHEMA_TEST_SUBDIR=%s",TEST_ROOT);

   bool ok=true;

   string events_header[15]={
      "capture_server_time_calculated","last_quote_server_time",
      "capture_gmt_time","capture_local_time","calculated_server_minus_gmt_seconds",
      "last_quote_lag_ms","clock_quality","poll_sequence","code","symbol","detail",
      "run_id","batch_sequence","interval_start_msc","interval_end_msc"
   };
   string events_row1[15]={
      "2026.11.17 16:10:00","2026.11.17 16:10:00",
      "2026.11.17 13:10:00","2026.11.17 19:10:00","10800",
      "0","calculated_only","101","CSV_TEST_EVENT","XAUUSD",
      "Detail comma, quote \"CSV\"; CR\rLF\nUnicode café — end",
      "CSV_TEST_RUN_001","7","1794920000000","1794920000500"
   };
   string events_row2[15]={
      "2026.11.17 16:10:01","2026.11.17 16:10:01",
      "2026.11.17 13:10:01","2026.11.17 19:10:01","10800",
      "0","calculated_only","102","CSV_TEST_EVENT_2","XAUUSD",
      "Second row: comma, quote \"two\" and CRLF\r\ncafé",
      "CSV_TEST_RUN_001","8","1794920000500","1794920001000"
   };
   ok=WriteSchemaFile("events.csv",events_header,events_row1,events_row2) && ok;

   string metrics_header[25]={
      "run_id","poll_sequence","symbol","batch_sequence",
      "requested_from_msc","requested_count","cursor_initialized_before",
      "cursor_msc_before","cursor_occurrences_before",
      "call_started_server_time_calculated","call_finished_server_time_calculated",
      "call_started_gmt_time","call_finished_gmt_time",
      "started_monotonic_us","finished_monotonic_us","duration_us",
      "returned_count","copy_error","api_status","boundary_status","batch_capped",
      "cursor_msc_after","cursor_occurrences_after","rows_persisted","outcome"
   };
   string metrics_row1[25]={
      "CSV_TEST_RUN_001","101","XAUUSD","7",
      "1794920000000","20000","true","1794920000000","1",
      "2026.11.17 16:10:00","2026.11.17 16:10:00",
      "2026.11.17 13:10:00","2026.11.17 13:10:00",
      "1794920000000000","1794920000005000","5000",
      "1","0","OK","VERIFIED","false",
      "1794920001000","1","1","VERIFIED"
   };
   string metrics_row2[25]={
      "CSV_TEST_RUN_001","102","XAUUSD","8",
      "1794920001000","20000","true","1794920001000","1",
      "2026.11.17 16:10:00","2026.11.17 16:10:01",
      "2026.11.17 13:10:00","2026.11.17 13:10:01",
      "1794920000005000","1794920000010000","5000",
      "2","0","OK","VERIFIED","false",
      "1794920002000","1","2","VERIFIED"
   };
   ok=WriteSchemaFile("tick_poll_metrics.csv",metrics_header,metrics_row1,metrics_row2) && ok;

   string manifest_header[2]={"field","value"};
   string manifest_row1[2]={"run_id","CSV_TEST_RUN_001"};
   string manifest_row2[2]={"diagnostic","value, quote \"tag\"\r\nUnicode café"};
   ok=WriteSchemaFile("manifest.csv",manifest_header,manifest_row1,manifest_row2) && ok;

   string clock_header[10]={
      "poll_sequence","server_time_calculated","last_quote_server_time",
      "gmt_time","local_time","calculated_server_minus_gmt_seconds",
      "last_quote_lag_ms","clock_quality","terminal_connected","terminal_trade_allowed"
   };
   string clock_row1[10]={
      "101","2026.11.17 16:10:00","2026.11.17 16:10:00",
      "2026.11.17 13:10:00","2026.11.17 19:10:00","10800",
      "0","calculated_only","false","false"
   };
   string clock_row2[10]={
      "102","2026.11.17 16:10:01","2026.11.17 16:10:01",
      "2026.11.17 13:10:01","2026.11.17 19:10:01","10800",
      "0","calculated_only","false","false"
   };
   ok=WriteSchemaFile("clock_samples.csv",clock_header,clock_row1,clock_row2) && ok;

   string symbols_header[35]={
      "observed_server_time_calculated","last_quote_server_time","reason","symbol",
      "description","path","base_currency","profit_currency","margin_currency",
      "digits","point","contract_size","tick_size","tick_value","tick_value_profit",
      "tick_value_loss","volume_min","volume_max","volume_step","volume_limit",
      "trade_calc_mode","trade_mode","execution_mode","filling_mode_flags",
      "order_mode_flags","stops_level_points","freeze_level_points","swap_mode",
      "swap_long","swap_short","bid","ask","quote_time_server","has_tick","spec_fingerprint"
   };
   string symbols_row1[35]={
      "2026.11.17 16:10:00","2026.11.17 16:10:00","RUN_START","XAUUSD",
      "Gold, \"Premium\"\r\nSpot café","Metals\\Gold, Spot/XAU","XAU","USD","USD",
      "2","0.0100000000","100.0000000000","0.0100000000","1.0000000000",
      "1.0000000000","1.0000000000","0.01000000","100.00000000","0.01000000",
      "0.00000000","SYMBOL_CALC_MODE_CFD","SYMBOL_TRADE_MODE_FULL",
      "SYMBOL_TRADE_EXECUTION_MARKET","3","127","0","0","SYMBOL_SWAP_MODE_POINTS",
      "0.00000000","0.00000000","3856.17","3856.58","2026.11.17 16:10:00",
      "true","0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF"
   };
   string symbols_row2[35]={
      "2026.11.17 16:10:01","2026.11.17 16:10:01","SPEC_CHANGE","XAUUSD",
      "Gold spot, standard","Metals\\Gold/Spot","XAU","USD","USD",
      "2","0.0100000000","100.0000000000","0.0100000000","1.0000000000",
      "1.0000000000","1.0000000000","0.01000000","100.00000000","0.01000000",
      "0.00000000","SYMBOL_CALC_MODE_CFD","SYMBOL_TRADE_MODE_FULL",
      "SYMBOL_TRADE_EXECUTION_MARKET","3","127","0","0","SYMBOL_SWAP_MODE_POINTS",
      "0.00000000","0.00000000","3856.18","3856.59","2026.11.17 16:10:01",
      "true","1123456789ABCDEF0123456789ABCDEF0123456789ABCDEF0123456789ABCDEF"
   };
   ok=WriteSchemaFile("symbols.csv",symbols_header,symbols_row1,symbols_row2) && ok;

   string sessions_header[8]={
      "symbol","session_type","day","session_index",
      "from_seconds_after_midnight","to_seconds_after_midnight","from_hhmm","to_hhmm"
   };
   string sessions_row1[8]={
      "XAUUSD","QUOTE","TUESDAY","0","0","86399","00:00","23:59"
   };
   string sessions_row2[8]={
      "XAUUSD","TRADE","WEDNESDAY","0","0","86399","00:00","23:59"
   };
   ok=WriteSchemaFile("sessions.csv",sessions_header,sessions_row1,sessions_row2) && ok;

   string quotes_header[20]={
      "poll_sequence","symbol","capture_server_time_calculated","last_quote_server_time",
      "capture_gmt_time","capture_local_time","calculated_server_minus_gmt_seconds",
      "last_quote_lag_ms","clock_quality","tick_time_server","tick_time_msc_server",
      "quote_age_calculated_ms","bid","ask","spread_price","last","volume",
      "volume_real","tick_flags","status"
   };
   string quotes_row1[20]={
      "101","XAUUSD","2026.11.17 16:10:00","2026.11.17 16:10:00",
      "2026.11.17 13:10:00","2026.11.17 19:10:00","10800","0",
      "calculated_only","2026.11.17 16:09:59","1794920000000","1000",
      "3856.17","3856.58","0.41","0.00","0","0.00000000","1030","quote_observed"
   };
   string quotes_row2[20]={
      "102","XAUUSD","2026.11.17 16:10:01","2026.11.17 16:10:01",
      "2026.11.17 13:10:01","2026.11.17 19:10:01","10800","0",
      "calculated_only","2026.11.17 16:10:00","1794920001000","1000",
      "3856.18","3856.59","0.41","0.00","0","0.00000000","1030","quote_observed"
   };
   ok=WriteSchemaFile("quote_snapshots.csv",quotes_header,quotes_row1,quotes_row2) && ok;

   string ticks_header[25]={
      "symbol","run_id","batch_sequence","tick_sequence",
      "tick_time_server","tick_time_msc_server","receive_server_time_calculated",
      "last_quote_server_time","receive_gmt_time","receive_local_time",
      "calculated_server_minus_gmt_seconds","last_quote_lag_ms","clock_quality",
      "tick_age_calculated_server_ms","flags","bid","ask","last","volume","volume_real",
      "boundary_status","copy_error","batch_returned_count","batch_fresh_count","batch_capped"
   };
   string ticks_row1[25]={
      "XAUUSD","CSV_TEST_RUN_001","7","1","2026.11.17 16:09:59",
      "1794920000000","2026.11.17 16:10:00","2026.11.17 16:10:00",
      "2026.11.17 13:10:00","2026.11.17 19:10:00","10800","0",
      "calculated_only","1000","1030","3856.17","3856.58","0.00",
      "0","0.00000000","VERIFIED","0","2","2","false"
   };
   string ticks_row2[25]={
      "XAUUSD","CSV_TEST_RUN_001","7","2","2026.11.17 16:10:00",
      "1794920001000","2026.11.17 16:10:01","2026.11.17 16:10:01",
      "2026.11.17 13:10:01","2026.11.17 19:10:01","10800","0",
      "calculated_only","1000","1030","3856.18","3856.59","0.00",
      "0","0.00000000","VERIFIED","0","2","2","false"
   };
   ok=WriteSchemaFile("ticks_XAUUSD_20261117_16.csv",ticks_header,ticks_row1,ticks_row2) && ok;

   string bars_header[12]={
      "symbol","timeframe","bar_open_server_time","open","high","low","close",
      "tick_volume","real_volume","spread_points","is_completed","is_historical_seed"
   };
   string bars_row1[12]={
      "XAUUSD","M1","2026.11.17 16:09:00","3855.00","3856.00","3854.50",
      "3855.50","123","0","35","true","true"
   };
   string bars_row2[12]={
      "XAUUSD","M1","2026.11.17 16:10:00","3855.50","3856.50","3855.00",
      "3856.00","98","0","35","true","false"
   };
   ok=WriteSchemaFile("bars_XAUUSD_M1_20261117.csv",bars_header,bars_row1,bars_row2) && ok;

   string forming_header[13]={
      "symbol","timeframe","bar_open_server_time","sampled_server_time_calculated",
      "last_quote_server_time","open","high","low","close","tick_volume",
      "real_volume","spread_points","status"
   };
   string forming_row1[13]={
      "XAUUSD","M1","2026.11.17 16:10:00","2026.11.17 16:10:01",
      "2026.11.17 16:10:01","3855.50","3856.50","3855.25","3856.25",
      "45","0","35","forming_sample"
   };
   string forming_row2[13]={
      "XAUUSD","M1","2026.11.17 16:11:00","2026.11.17 16:11:01",
      "2026.11.17 16:11:01","3856.25","3856.75","3856.00","3856.50",
      "57","0","35","forming_sample"
   };
   ok=WriteSchemaFile("forming_bars.csv",forming_header,forming_row1,forming_row2) && ok;

   ok=WriteLegacyPrefixThenBinaryAppend() && ok;

   PrintFormat("CSV_SCHEMA_APPEND_SUMMARY=PASS_CANDIDATE schemas=10 files=%s",
               ok?"all":"some_failed");
   PrintFormat("CSV_SCHEMA_APPEND_COMMON_ROOT=%s\\Files\\%s",
               TerminalInfoString(TERMINAL_COMMONDATA_PATH),TEST_ROOT);

   if(ok)
      Print("CSV_SCHEMA_APPEND_STATUS=WRITE_PASS");
   else
      Print("CSV_SCHEMA_APPEND_STATUS=FAIL");
}
