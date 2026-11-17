#property strict
#property service
#property description "Offline per-row vs 100-row buffered binary vs legacy CSV writer benchmark."

#include "..\JollaCsvWriter.mqh"

#define CHUNK_ROWS 100

void FillBenchmarkRow(const int index,const int batch_size,string &tick[])
{
   tick[0]="XAUUSD";
   tick[1]="CSV_TEST_RUN";
   tick[2]="1";
   tick[3]=IntegerToString(index);
   tick[4]="2026.11.17 12:00:00";
   tick[5]=IntegerToString(StringToInteger("1794920000000")+(long)(index-1));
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
   tick[22]=IntegerToString(batch_size);
   tick[23]=IntegerToString(batch_size);
   tick[24]="false";
}

bool WriteLegacyRow(const int handle,const string &fields[])
{
   uint written=FileWrite(handle,
      fields[0],fields[1],fields[2],fields[3],fields[4],
      fields[5],fields[6],fields[7],fields[8],fields[9],
      fields[10],fields[11],fields[12],fields[13],fields[14],
      fields[15],fields[16],fields[17],fields[18],fields[19],
      fields[20],fields[21],fields[22],fields[23],fields[24]);
   return (written>0);
}

bool WriteBinaryChunk(const int handle,const string &chunk)
{
   if(StringLen(chunk)<=0)
      return true;

   uchar bytes[];
   int copied=StringToCharArray(chunk,bytes,0,WHOLE_ARRAY,CP_UTF8);
   if(copied<=1 || ArraySize(bytes)<copied)
      return false;

   int payload_bytes=copied-1;
   uint written=FileWriteArray(handle,bytes,0,payload_bytes);
   return (written==(uint)payload_bytes);
}

bool PrepareOutput(const string filename)
{
   if(FileIsExist(filename))
   {
      if(!FileDelete(filename))
      {
         PrintFormat("CSV_PERF_STATUS=FAIL stage=delete file=%s error=%d",
                     filename,GetLastError());
         return false;
      }
   }
   return (!FileIsExist(filename));
}

bool RunPerRowBinary(const int row_count,const string &header[])
{
   string filename=StringFormat("jolla_csv_perf_per_row_%d.csv",row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_BIN);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=open_per_row file=%s error=%d",
                  filename,GetLastError());
      return false;
   }

   bool ok=JollaCsvWriteRow(handle,header);
   string tick[25];
   ulong started=GetMicrosecondCount();
   for(int i=1;i<=row_count && ok;i++)
   {
      FillBenchmarkRow(i,row_count,tick);
      ok=JollaCsvWriteRow(handle,tick);
   }
   ulong elapsed=GetMicrosecondCount()-started;
   FileFlush(handle);
   ulong bytes=FileSize(handle);
   FileClose(handle);

   if(!ok)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=per_row_write rows=%d error=%d",
                  row_count,GetLastError());
      return false;
   }

   PrintFormat("CSV_PERF_RESULT rows=%d writer=per_row_binary elapsed_us=%I64u bytes=%I64u write_calls=%d",
               row_count,elapsed,bytes,row_count);
   return true;
}

bool RunChunkedBinary(const int row_count,const string &header[])
{
   string filename=StringFormat("jolla_csv_perf_chunked_binary_%d.csv",row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_BIN);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=open_chunked file=%s error=%d",
                  filename,GetLastError());
      return false;
   }

   bool ok=JollaCsvWriteRow(handle,header);
   string tick[25];
   string chunk="";
   int pending=0;
   int chunk_writes=0;
   ulong started=GetMicrosecondCount();

   for(int i=1;i<=row_count && ok;i++)
   {
      FillBenchmarkRow(i,row_count,tick);
      string record;
      ok=JollaCsvSerializeRow(tick,record);
      if(!ok)
         break;

      chunk+=record;
      pending++;

      if(pending>=CHUNK_ROWS || i==row_count)
      {
         ok=WriteBinaryChunk(handle,chunk);
         if(ok)
         {
            chunk_writes++;
            chunk="";
            pending=0;
         }
      }
   }

   ulong elapsed=GetMicrosecondCount()-started;
   FileFlush(handle);
   ulong bytes=FileSize(handle);
   FileClose(handle);

   if(!ok || pending!=0)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=chunked_write rows=%d pending=%d error=%d",
                  row_count,pending,GetLastError());
      return false;
   }

   PrintFormat("CSV_PERF_RESULT rows=%d writer=chunked_binary chunk_rows=%d elapsed_us=%I64u bytes=%I64u chunks=%d",
               row_count,CHUNK_ROWS,elapsed,bytes,chunk_writes);
   return true;
}

bool RunLegacyCsv(const int row_count,const string &header[])
{
   string filename=StringFormat("jolla_csv_perf_legacy_%d.csv",row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_CSV|FILE_ANSI,
                       StringGetCharacter(",",0),CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=open_legacy file=%s error=%d",
                  filename,GetLastError());
      return false;
   }

   bool ok=WriteLegacyRow(handle,header);
   string tick[25];
   ulong started=GetMicrosecondCount();
   for(int i=1;i<=row_count && ok;i++)
   {
      FillBenchmarkRow(i,row_count,tick);
      ok=WriteLegacyRow(handle,tick);
   }
   ulong elapsed=GetMicrosecondCount()-started;
   FileFlush(handle);
   ulong bytes=FileSize(handle);
   FileClose(handle);

   if(!ok)
   {
      PrintFormat("CSV_PERF_STATUS=FAIL stage=legacy_write rows=%d error=%d",
                  row_count,GetLastError());
      return false;
   }

   PrintFormat("CSV_PERF_RESULT rows=%d writer=legacy_filewrite elapsed_us=%I64u bytes=%I64u write_calls=%d",
               row_count,elapsed,bytes,row_count);
   return true;
}

void OnStart()
{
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

   int row_counts[6]={1,10,100,1000,5000,20000};
   bool ok=true;

   Print("CSV_PERF_START chunk_rows=100 writers=per_row_binary,chunked_binary,legacy_filewrite");
   for(int i=0;i<ArraySize(row_counts);i++)
   {
      int rows=row_counts[i];
      ok=RunPerRowBinary(rows,header) && ok;
      ok=RunChunkedBinary(rows,header) && ok;
      ok=RunLegacyCsv(rows,header) && ok;
   }

   if(ok)
      Print("CSV_PERF_STATUS=WRITE_PASS");
   else
      Print("CSV_PERF_STATUS=FAIL");
}
