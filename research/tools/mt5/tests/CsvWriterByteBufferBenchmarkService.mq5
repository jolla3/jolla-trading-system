#property strict
#property service
#property description "Offline per-row vs bounded UTF-8 byte buffers vs legacy CSV writer benchmark."

#include "..\JollaCsvWriter.mqh"

#define TRIAL_COUNT 3
#define BUFFER_64K 65536
#define BUFFER_256K 262144

ulong g_elapsed_us[6][4][3];
int g_file_write_calls[6][4][3];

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

bool PrepareOutput(const string filename)
{
   if(FileIsExist(filename))
   {
      if(!FileDelete(filename))
      {
         PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=delete file=%s error=%d",
                     filename,GetLastError());
         return false;
      }
   }
   return (!FileIsExist(filename));
}

bool WriteByteChunk(const int handle,const uchar &bytes[],const int count)
{
   if(count<=0)
      return true;

   uint written=FileWriteArray(handle,bytes,0,count);
   return (written==(uint)count);
}

bool FlushByteBuffer(const int handle,uchar &buffer[],
                     int &buffer_used,int &write_calls)
{
   if(buffer_used<=0)
      return true;

   if(!WriteByteChunk(handle,buffer,buffer_used))
      return false;

   write_calls++;
   buffer_used=0;
   return true;
}

bool AppendRecordToByteBuffer(const int handle,const string &record,
                              uchar &row_bytes[],uchar &buffer[],
                              const int buffer_capacity,int &buffer_used,
                              int &write_calls)
{
   int copied=StringToCharArray(record,row_bytes,0,WHOLE_ARRAY,CP_UTF8);

   // WHOLE_ARRAY includes one terminal NUL; it is not CSV payload.
   if(copied<=1 || ArraySize(row_bytes)<copied)
      return false;

   int payload_bytes=copied-1;
   if(payload_bytes<=0)
      return false;

   // An unusually large single row is never split across file writes.
   if(payload_bytes>buffer_capacity)
   {
      if(!FlushByteBuffer(handle,buffer,buffer_used,write_calls))
         return false;

      if(!WriteByteChunk(handle,row_bytes,payload_bytes))
         return false;

      write_calls++;
      return true;
   }

   if(buffer_used+payload_bytes>buffer_capacity)
   {
      if(!FlushByteBuffer(handle,buffer,buffer_used,write_calls))
         return false;
   }

   int copied_bytes=ArrayCopy(buffer,row_bytes,buffer_used,0,payload_bytes);
   if(copied_bytes!=payload_bytes)
      return false;

   buffer_used+=payload_bytes;

   if(buffer_used==buffer_capacity)
      return FlushByteBuffer(handle,buffer,buffer_used,write_calls);

   return true;
}

bool RunPerRowBinary(const int row_count,const int row_index,const int trial,const string &header[])
{
   string filename=StringFormat("jolla_csv_bytebuf_perf_per_row_%d.csv",row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_BIN);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=open_per_row file=%s error=%d",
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
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=per_row_write rows=%d error=%d",
                  row_count,GetLastError());
      return false;
   }

   g_elapsed_us[row_index][0][trial-1]=elapsed;
   g_file_write_calls[row_index][0][trial-1]=row_count;
   return true;
}

bool RunByteBuffer(const int row_count,const int row_index,const int trial,
                   const int writer_index,const string stem,
                   const int buffer_capacity,const string &header[])
{
   string filename=StringFormat("jolla_csv_bytebuf_perf_%s_%d.csv",stem,row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_BIN);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=open_buffer file=%s error=%d",
                  filename,GetLastError());
      return false;
   }

   uchar buffer[];
   if(ArrayResize(buffer,buffer_capacity)!=buffer_capacity)
   {
      FileClose(handle);
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=allocate_buffer capacity=%d error=%d",
                  buffer_capacity,GetLastError());
      return false;
   }

   uchar row_bytes[];
   bool ok=JollaCsvWriteRow(handle,header);
   string tick[25];
   int buffer_used=0;
   int write_calls=0;
   ulong started=GetMicrosecondCount();

   for(int i=1;i<=row_count && ok;i++)
   {
      FillBenchmarkRow(i,row_count,tick);

      string record;
      ok=JollaCsvSerializeRow(tick,record);
      if(!ok)
         break;

      ok=AppendRecordToByteBuffer(handle,record,row_bytes,buffer,
                                  buffer_capacity,buffer_used,write_calls);
   }

   if(ok)
      ok=FlushByteBuffer(handle,buffer,buffer_used,write_calls);

   ulong elapsed=GetMicrosecondCount()-started;
   FileFlush(handle);
   ulong bytes=FileSize(handle);
   FileClose(handle);

   if(!ok)
   {
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=buffer_write rows=%d capacity=%d error=%d",
                  row_count,buffer_capacity,GetLastError());
      return false;
   }

   g_elapsed_us[row_index][writer_index][trial-1]=elapsed;
   g_file_write_calls[row_index][writer_index][trial-1]=write_calls;
   return true;
}

bool RunLegacyCsv(const int row_count,const int row_index,const int trial,const string &header[])
{
   string filename=StringFormat("jolla_csv_bytebuf_perf_legacy_%d.csv",row_count);
   if(!PrepareOutput(filename))
      return false;

   int handle=FileOpen(filename,FILE_WRITE|FILE_CSV|FILE_ANSI,
                       StringGetCharacter(",",0),CP_UTF8);
   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=open_legacy file=%s error=%d",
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
      PrintFormat("CSV_BYTEBUF_STATUS=FAIL stage=legacy_write rows=%d error=%d",
                  row_count,GetLastError());
      return false;
   }

   g_elapsed_us[row_index][3][trial-1]=elapsed;
   g_file_write_calls[row_index][3][trial-1]=row_count;
   return true;
}

bool RunWriterOrder(const int row_count,const int row_index,const int trial,
                    const string &header[])
{
   // Rotate the leading writer across the three trials to reduce order bias.
   int first=(trial-1)%4;

   for(int offset=0;offset<4;offset++)
   {
      int writer=(first+offset)%4;
      bool ok=false;

      if(writer==0)
         ok=RunPerRowBinary(row_count,row_index,trial,header);
      else if(writer==1)
         ok=RunByteBuffer(row_count,row_index,trial,1,"buffer_64k",BUFFER_64K,header);
      else if(writer==2)
         ok=RunByteBuffer(row_count,row_index,trial,2,"buffer_256k",BUFFER_256K,header);
      else
         ok=RunLegacyCsv(row_count,row_index,trial,header);

      if(!ok)
         return false;
   }

   return true;
}

ulong Median3(const ulong first,const ulong second,const ulong third)
{
   ulong a=first;
   ulong b=second;
   ulong c=third;
   ulong temp;

   if(a>b) { temp=a; a=b; b=temp; }
   if(b>c) { temp=b; b=c; c=temp; }
   if(a>b) { temp=a; a=b; b=temp; }
   return b;
}

void PrintBenchmarkSummary(const int row_count,const int row_index)
{
   PrintFormat("CSV_BYTEBUF_RESULT rows=%d trials=3 per_row_us=%I64u/%I64u/%I64u median_us=%I64u calls=%d buffer_64k_us=%I64u/%I64u/%I64u median_us=%I64u calls=%d buffer_256k_us=%I64u/%I64u/%I64u median_us=%I64u calls=%d legacy_us=%I64u/%I64u/%I64u median_us=%I64u calls=%d",
      row_count,
      g_elapsed_us[row_index][0][0],g_elapsed_us[row_index][0][1],g_elapsed_us[row_index][0][2],
      Median3(g_elapsed_us[row_index][0][0],g_elapsed_us[row_index][0][1],g_elapsed_us[row_index][0][2]),
      g_file_write_calls[row_index][0][2],
      g_elapsed_us[row_index][1][0],g_elapsed_us[row_index][1][1],g_elapsed_us[row_index][1][2],
      Median3(g_elapsed_us[row_index][1][0],g_elapsed_us[row_index][1][1],g_elapsed_us[row_index][1][2]),
      g_file_write_calls[row_index][1][2],
      g_elapsed_us[row_index][2][0],g_elapsed_us[row_index][2][1],g_elapsed_us[row_index][2][2],
      Median3(g_elapsed_us[row_index][2][0],g_elapsed_us[row_index][2][1],g_elapsed_us[row_index][2][2]),
      g_file_write_calls[row_index][2][2],
      g_elapsed_us[row_index][3][0],g_elapsed_us[row_index][3][1],g_elapsed_us[row_index][3][2],
      Median3(g_elapsed_us[row_index][3][0],g_elapsed_us[row_index][3][1],g_elapsed_us[row_index][3][2]),
      g_file_write_calls[row_index][3][2]);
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

   Print("CSV_BYTEBUF_START trials=3 buffers=65536,262144 writers=per_row_binary,buffer_64k,buffer_256k,legacy_filewrite");

   for(int i=0;i<ArraySize(row_counts) && ok;i++)
   {
      for(int trial=1;trial<=TRIAL_COUNT && ok;trial++)
         ok=RunWriterOrder(row_counts[i],i,trial,header);

      if(ok)
         PrintBenchmarkSummary(row_counts[i],i);
   }

   if(ok)
      Print("CSV_BYTEBUF_STATUS=WRITE_PASS");
   else
      Print("CSV_BYTEBUF_STATUS=FAIL");
}
