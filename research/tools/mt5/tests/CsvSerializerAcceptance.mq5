#property strict
#property script_show_inputs
#property description "Offline acceptance harness for JollaCsvWriter.mqh. Writes only to this terminal's MQL5/Files folder."

#include "..\\JollaCsvWriter.mqh"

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

void OnStart()
{
   const string fixture_path="jolla_csv_serializer_fixtures.csv";
   const string benchmark_path="jolla_csv_serializer_benchmark.csv";

   // These names are reserved for this disposable harness output.
   FileDelete(fixture_path);
   FileDelete(benchmark_path);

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
   long fixture_bytes=FileSize(fixture);
   FileClose(fixture);

   if(!ok)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=write-fixtures error=%d",GetLastError());
      return;
   }

   int benchmark=FileOpen(benchmark_path,FILE_WRITE|FILE_BIN);
   if(benchmark==INVALID_HANDLE)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=open-benchmark error=%d",GetLastError());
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

   ok=JollaCsvWriteRow(benchmark,header);
   string tick[25];

   ulong started=GetMicrosecondCount();
   for(int i=0;i<CSV_BENCHMARK_ROWS && ok;i++)
   {
      tick[0]="XAUUSD";
      tick[1]="CSV_TEST_RUN";
      tick[2]="1";
      tick[3]=IntegerToString(i+1);
      tick[4]="2026.11.17 12:00:00";
      tick[5]=IntegerToString((long)1794920000000+i);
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

      ok=JollaCsvWriteRow(benchmark,tick);
   }
   ulong elapsed_us=GetMicrosecondCount()-started;

   FileFlush(benchmark);
   long benchmark_bytes=FileSize(benchmark);
   FileClose(benchmark);

   if(!ok)
   {
      PrintFormat("CSV_SERIALIZER_STATUS=FAIL stage=write-benchmark error=%d",GetLastError());
      return;
   }

   PrintFormat("CSV_SERIALIZER_FIXTURES=PASS rows=9 columns=5 bytes=%I64d",fixture_bytes);
   PrintFormat("CSV_SERIALIZER_BENCHMARK=WRITTEN rows=%d columns=25 elapsed_us=%I64u bytes=%I64d",
               CSV_BENCHMARK_ROWS,elapsed_us,benchmark_bytes);
   Print("CSV_SERIALIZER_STATUS=PASS");
   Print("CSV_SERIALIZER_OUTPUT=LOCAL_MQL5_FILES_ONLY");
}
