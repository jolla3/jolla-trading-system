#property strict
#property service
#property description "Chart-independent offline acceptance service for JollaCsvWriter.mqh. Writes only to this terminal's MQL5/Files folder."

#include "..\JollaCsvWriter.mqh"

#define CSV_BENCHMARK_ROWS 20000

bool WriteFixture(const int handle,
                  const string case_id,
                  const string field_a,
                  const string field_b,
                  const string field_c,
                  const string field_d)
{
   string fields[5];
   fields[0]=case_id;
   fields[1]=field_a;
   fields[2]=field_b;
   fields[3]=field_c;
   fields[4]=field_d;
   return JollaCsvWriteRow(handle,fields);
}

void FillBenchmarkRow(const int index,string &tick[])
{
   tick[0]="XAUUSD";
   tick[1]="CSV_TEST_RUN";
   tick[2]="1";
   tick[3]=IntegerToString(index+1);
   tick[4]="2026.11.17 12:00:00";
   tick[5]=IntegerToString(1794920000000+index);
   tick[6]="2026.11.17 12:00:01";
   tick[7]="2026.11.17 12:00:01";
   tick[8]="2026.11.17 10:00:01";
   tick[9]="2026.11.17 13:00:01";
   tick[10]="7200";
   tick[11]="100";
   tick[12]="calculated_only";
   tick[13]="1000";
   tick[14]="1030";
   tick[15]="3856.17";
   tick[16]="3856.58";
   tick[17]="0.00";
   tick[18]="0";
   tick[19]="0.00000000";
   tick[20]="VERIFIED";
   tick[21]="0";
   tick[22]=IntegerToString(CSV_BENCHMARK_ROWS);
   tick[23]=IntegerToString(CSV_BENCHMARK_ROWS);
   tick[24]="false";
}

bool WriteLegacyBenchmarkRow(const int handle,const string &fields[])
{
   uint written=FileWrite(handle,
      fields[0],fields[1],fields[2],fields[3],fields[4],
      fields[5],fields[6],fields[7],fields[8],fields[9],
      fields[10],fields[11],fields[12],fields[13],fields[14],
      fields[15],fields[16],fields[17],fields[18],fields[19],
      fields[20],fields[21],fields[22],fields[23],fields[24]);
   return (written>0);
}

void OnStart()
{
   const string fixture_path="jolla_csv_serializer_fixtures.csv";
   const string binary_benchmark_path="jolla_csv_serializer_binary_benchmark.csv";
   const string legacy_benchmark_path="jolla_csv_serializer_legacy_benchmark.csv";

   // These names are reserved for this disposable harness output.
   FileDelete(fixture_path);
   FileDelete(binary_benchmark_path);
   FileDelete(legacy_benchmark_path);

   int fixture=FileOpen(fixture_path,FILE_WRITE|FILE_BIN);
   if(fixture==INVALID_HANDLE)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=open-fixtures error=%d",GetLastError());
      return;
   }

   bool ok=true;
   ok=ok && WriteFixture(fixture,"case_id","field_a","field_b","field_c","field_d");
   ok=ok && WriteFixture(fixture,"plain","XAUUSD","LIVE","ok","000123");
   ok=ok && WriteFixture(fixture,"comma","bid,ask","left,right","","2,3");
   ok=ok && WriteFixture(fixture,"quote","say \"hello\"","\"quoted\"","","end");
   ok=ok && WriteFixture(fixture,"cr","carriage\rreturn","","","");
   ok=ok && WriteFixture(fixture,"lf","line\nbreak","","","");
   ok=ok && WriteFixture(fixture,"crlf","line\r\nbreak","","","");
   ok=ok && WriteFixture(fixture,"unicode","Kiswahili: café — bei","Zażółć gęślą jaźń","","");
   ok=ok && WriteFixture(fixture,"numeric-strings","000123","001.2300","false","-0.000");
   ok=ok && WriteFixture(fixture,"mixed","comma, quote \" and LF\nplus CR\rend","plain","","trailing,comma,");

   FileFlush(fixture);
   ulong fixture_bytes=FileSize(fixture);
   FileClose(fixture);
   if(!ok)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=write-fixtures error=%d",GetLastError());
      return;
   }

   string header[25]={
      "symbol","run_id","batch_sequence","tick_sequence",
      "tick_time_server","tick_time_msc_server",
      "receive_server_time_calculated","last_quote_server_time",
      "receive_gmt_time","receive_local_time",
      "calculated_server_minus_gmt_seconds","last_quote_lag_ms",
      "clock_quality","tick_age_calculated_server_ms","flags",
      "bid","ask","last","volume","volume_real",
      "boundary_status","copy_error","batch_returned_count",
      "batch_fresh_count","batch_capped"
   };

   int binary=FileOpen(binary_benchmark_path,FILE_WRITE|FILE_BIN);
   if(binary==INVALID_HANDLE)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=open-binary-benchmark error=%d",GetLastError());
      return;
   }
   ok=JollaCsvWriteRow(binary,header);
   string tick[25];
   ulong binary_started=GetMicrosecondCount();
   for(int i=0;i<CSV_BENCHMARK_ROWS && ok;i++)
   {
      FillBenchmarkRow(i,tick);
      ok=JollaCsvWriteRow(binary,tick);
   }
   ulong binary_elapsed_us=GetMicrosecondCount()-binary_started;
   FileFlush(binary);
   ulong binary_bytes=FileSize(binary);
   FileClose(binary);
   if(!ok)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=write-binary-benchmark error=%d",GetLastError());
      return;
   }

   int legacy=FileOpen(legacy_benchmark_path,
                       FILE_WRITE|FILE_CSV|FILE_ANSI,
                       StringGetCharacter(",",0),CP_UTF8);
   if(legacy==INVALID_HANDLE)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=open-legacy-benchmark error=%d",GetLastError());
      return;
   }
   if(FileWrite(legacy,
      header[0],header[1],header[2],header[3],header[4],
      header[5],header[6],header[7],header[8],header[9],
      header[10],header[11],header[12],header[13],header[14],
      header[15],header[16],header[17],header[18],header[19],
      header[20],header[21],header[22],header[23],header[24])==0)
      ok=false;

   ulong legacy_started=GetMicrosecondCount();
   for(int i=0;i<CSV_BENCHMARK_ROWS && ok;i++)
   {
      FillBenchmarkRow(i,tick);
      ok=WriteLegacyBenchmarkRow(legacy,tick);
   }
   ulong legacy_elapsed_us=GetMicrosecondCount()-legacy_started;
   FileFlush(legacy);
   ulong legacy_bytes=FileSize(legacy);
   FileClose(legacy);
   if(!ok)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=write-legacy-benchmark error=%d",GetLastError());
      return;
   }

   PrintFormat("CSV_SERIALIZER_FIXTURES=WRITTEN data_rows=9 columns=5 bytes=%I64u",fixture_bytes);
   PrintFormat("CSV_SERIALIZER_BINARY_BENCHMARK=WRITTEN rows=%d elapsed_us=%I64u bytes=%I64u",
               CSV_BENCHMARK_ROWS,binary_elapsed_us,binary_bytes);
   PrintFormat("CSV_SERIALIZER_LEGACY_BENCHMARK=WRITTEN rows=%d elapsed_us=%I64u bytes=%I64u",
               CSV_BENCHMARK_ROWS,legacy_elapsed_us,legacy_bytes);
   Print("CSV_SERIALIZER_STATUS=WRITE_PASS");
   Print("CSV_SERIALIZER_OUTPUT=LOCAL_MQL5_FILES_ONLY");
}
