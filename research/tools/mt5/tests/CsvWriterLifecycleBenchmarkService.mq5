#property strict
#property service
#property description "Offline production-lifecycle FILE_COMMON CSV writer benchmark."

#include "..\JollaCsvWriter.mqh"

#define ROW_CASES 6
#define WRITER_COUNT 2
#define TRIAL_COUNT 3
#define BATCH_REPEATS 5
#define POLL_APPEND_REPEATS 500

const string TEST_ROOT="jolla_csv_writer_lifecycle_benchmark_20261117";
const int BINARY_APPEND_FLAGS=FILE_READ|FILE_WRITE|FILE_BIN|FILE_COMMON|FILE_SHARE_READ;
const int LEGACY_APPEND_FLAGS=FILE_READ|FILE_WRITE|FILE_CSV|FILE_ANSI|FILE_COMMON|FILE_SHARE_READ;

long g_base_tick_msc=0;

ulong g_batch_write_us[ROW_CASES][WRITER_COUNT][TRIAL_COUNT];
ulong g_batch_full_us[ROW_CASES][WRITER_COUNT][TRIAL_COUNT];
ulong g_poll_write_us[WRITER_COUNT][TRIAL_COUNT];
ulong g_poll_full_us[WRITER_COUNT][TRIAL_COUNT];
ulong g_first_write_us[WRITER_COUNT][TRIAL_COUNT];
ulong g_first_full_us[WRITER_COUNT][TRIAL_COUNT];

string WriterName(const int writer)
{
   return (writer==0 ? "binary" : "legacy");
}

string TestPath(const string filename)
{
   return TEST_ROOT+"\\"+filename;
}

bool RemoveOwnedFile(const string relative_path)
{
   if(!FileIsExist(relative_path,FILE_COMMON))
      return true;

   if(!FileDelete(relative_path,FILE_COMMON))
   {
      PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=delete path=%s error=%d",
                  relative_path,GetLastError());
      return false;
   }

   return !FileIsExist(relative_path,FILE_COMMON);
}

int OpenCommonAppend(const string relative_path,const int writer)
{
   int handle=INVALID_HANDLE;

   if(writer==0)
      handle=FileOpen(relative_path,BINARY_APPEND_FLAGS);
   else
      handle=FileOpen(relative_path,LEGACY_APPEND_FLAGS,
                      StringGetCharacter(",",0),CP_UTF8);

   if(handle==INVALID_HANDLE)
   {
      PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=open writer=%s path=%s error=%d",
                  WriterName(writer),relative_path,GetLastError());
      return INVALID_HANDLE;
   }

   // Match OpenAppendCsv(): seek to EOF after every successful open.
   // The independent byte/record verifier detects any failed append positioning.
   FileSeek(handle,0,SEEK_END);
   return handle;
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

bool WriteRow(const int handle,const int writer,const string &fields[])
{
   if(writer==0)
      return JollaCsvWriteRow(handle,fields);

   return WriteLegacyRow(handle,fields);
}

bool WriteHeaderIfNew(const int handle,const int writer,const string &header[])
{
   // Match the production collector's IsNewFile() check on each append open.
   if(FileSize(handle)<=3)
      return WriteRow(handle,writer,header);

   return true;
}

bool SeedFileWithHeader(const string relative_path,const int writer,
                        const string &header[])
{
   if(!RemoveOwnedFile(relative_path))
      return false;

   int handle=OpenCommonAppend(relative_path,writer);
   if(handle==INVALID_HANDLE)
      return false;

   bool ok=WriteRow(handle,writer,header);
   FileFlush(handle);
   FileClose(handle);

   if(!ok)
   {
      PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=seed_header writer=%s path=%s error=%d",
                  WriterName(writer),relative_path,GetLastError());
      return false;
   }

   return true;
}

void FillTickHeader(string &header[])
{
   header[0]="symbol";
   header[1]="run_id";
   header[2]="batch_sequence";
   header[3]="tick_sequence";
   header[4]="tick_time_server";
   header[5]="tick_time_msc_server";
   header[6]="receive_server_time_calculated";
   header[7]="last_quote_server_time";
   header[8]="receive_gmt_time";
   header[9]="receive_local_time";
   header[10]="calculated_server_minus_gmt_seconds";
   header[11]="last_quote_lag_ms";
   header[12]="clock_quality";
   header[13]="tick_age_calculated_server_ms";
   header[14]="flags";
   header[15]="bid";
   header[16]="ask";
   header[17]="last";
   header[18]="volume";
   header[19]="volume_real";
   header[20]="boundary_status";
   header[21]="copy_error";
   header[22]="batch_returned_count";
   header[23]="batch_fresh_count";
   header[24]="batch_capped";
}

void FillTickRow(const int tick_sequence,const int batch_sequence,
                 const int batch_size,string &row[])
{
   row[0]="XAUUSD";
   row[1]="CSV_LIFECYCLE_TEST";
   row[2]=IntegerToString(batch_sequence);
   row[3]=IntegerToString(tick_sequence);
   int tick_second=(tick_sequence-1)/1000;
   int tick_millisecond=(tick_sequence-1)%1000;
   int receive_second=tick_second+1;
   row[4]=StringFormat("2026.11.17 12:00:%02d",tick_second);
   row[5]=IntegerToString(g_base_tick_msc+(long)tick_sequence-1);
   row[6]=StringFormat("2026.11.17 12:00:%02d",receive_second);
   row[7]=StringFormat("2026.11.17 12:00:%02d",receive_second);
   row[8]=StringFormat("2026.11.17 09:00:%02d",receive_second);
   row[9]=StringFormat("2026.11.17 12:00:%02d",receive_second);
   row[10]="10800";
   row[11]="0";
   row[12]="calculated_only";
   row[13]=IntegerToString(1000-tick_millisecond);
   row[14]="1030";
   row[15]="3856.17";
   row[16]="3856.58";
   row[17]="0.00";
   row[18]="0";
   row[19]="0.00000000";
   row[20]="VERIFIED";
   row[21]="0";
   row[22]=IntegerToString(batch_size);
   row[23]=IntegerToString(batch_size);
   row[24]="false";
}

void FillPollHeader(string &header[])
{
   header[0]="run_id";
   header[1]="poll_sequence";
   header[2]="symbol";
   header[3]="batch_sequence";
   header[4]="requested_from_msc";
   header[5]="requested_count";
   header[6]="cursor_initialized_before";
   header[7]="cursor_msc_before";
   header[8]="cursor_occurrences_before";
   header[9]="call_started_server_time_calculated";
   header[10]="call_finished_server_time_calculated";
   header[11]="call_started_gmt_time";
   header[12]="call_finished_gmt_time";
   header[13]="started_monotonic_us";
   header[14]="finished_monotonic_us";
   header[15]="duration_us";
   header[16]="returned_count";
   header[17]="copy_error";
   header[18]="api_status";
   header[19]="boundary_status";
   header[20]="batch_capped";
   header[21]="cursor_msc_after";
   header[22]="cursor_occurrences_after";
   header[23]="rows_persisted";
   header[24]="outcome";
}

void FillPollRow(const int poll_sequence,string &row[])
{
   long cursor=g_base_tick_msc+(long)poll_sequence;
   long monotonic=1000000+(long)poll_sequence*10;

   row[0]="CSV_LIFECYCLE_TEST";
   row[1]=IntegerToString(poll_sequence);
   row[2]="XAUUSD";
   row[3]=IntegerToString(poll_sequence);
   row[4]=IntegerToString(cursor);
   row[5]="20000";
   row[6]="true";
   row[7]=IntegerToString(cursor);
   row[8]="1";
   row[9]="2026.11.17 12:00:05";
   row[10]="2026.11.17 12:00:05";
   row[11]="2026.11.17 09:00:05";
   row[12]="2026.11.17 09:00:05";
   row[13]=IntegerToString(monotonic);
   row[14]=IntegerToString(monotonic+5);
   row[15]="5";
   row[16]="1";
   row[17]="0";
   row[18]="OK";
   row[19]="VERIFIED";
   row[20]="false";
   row[21]=IntegerToString(cursor+1);
   row[22]="1";
   row[23]="1";
   row[24]="OK";
}

bool RunTickBatchScenario(const int row_index,const int row_count,
                          const int writer,const int trial,
                          const string &header[])
{
   string filename=StringFormat("ticks_%s_rows_%d_trial_%d.csv",
                                WriterName(writer),row_count,trial);
   string relative_path=TestPath(filename);

   if(!SeedFileWithHeader(relative_path,writer,header))
      return false;

   ulong write_total=0;
   ulong full_total=0;

   for(int batch=1;batch<=BATCH_REPEATS;batch++)
   {
      ulong full_started=GetMicrosecondCount();
      int handle=OpenCommonAppend(relative_path,writer);
      if(handle==INVALID_HANDLE)
         return false;

      ulong write_started=GetMicrosecondCount();
      bool ok=WriteHeaderIfNew(handle,writer,header);

      for(int row=1;row<=row_count && ok;row++)
      {
         int sequence=(batch-1)*row_count+row;
         string fields[25];
         FillTickRow(sequence,batch,row_count,fields);
         ok=WriteRow(handle,writer,fields);
      }

      ulong write_finished=GetMicrosecondCount();
      FileFlush(handle);
      FileClose(handle);
      ulong full_finished=GetMicrosecondCount();

      if(!ok)
      {
         PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=tick_batch writer=%s rows=%d trial=%d batch=%d error=%d",
                     WriterName(writer),row_count,trial,batch,GetLastError());
         return false;
      }

      write_total+=(write_finished-write_started);
      full_total+=(full_finished-full_started);
   }

   g_batch_write_us[row_index][writer][trial-1]=write_total/BATCH_REPEATS;
   g_batch_full_us[row_index][writer][trial-1]=full_total/BATCH_REPEATS;
   return true;
}

bool RunPollMetricScenario(const int writer,const int trial,
                           const string &header[])
{
   string filename=StringFormat("poll_%s_trial_%d.csv",WriterName(writer),trial);
   string relative_path=TestPath(filename);

   if(!SeedFileWithHeader(relative_path,writer,header))
      return false;

   ulong write_total=0;
   ulong full_total=0;

   for(int poll=1;poll<=POLL_APPEND_REPEATS;poll++)
   {
      ulong full_started=GetMicrosecondCount();
      int handle=OpenCommonAppend(relative_path,writer);
      if(handle==INVALID_HANDLE)
         return false;

      ulong write_started=GetMicrosecondCount();
      bool ok=WriteHeaderIfNew(handle,writer,header);

      string fields[25];
      FillPollRow(poll,fields);
      if(ok)
         ok=WriteRow(handle,writer,fields);

      ulong write_finished=GetMicrosecondCount();
      FileFlush(handle);
      FileClose(handle);
      ulong full_finished=GetMicrosecondCount();

      if(!ok)
      {
         PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=poll_append writer=%s trial=%d poll=%d error=%d",
                     WriterName(writer),trial,poll,GetLastError());
         return false;
      }

      write_total+=(write_finished-write_started);
      full_total+=(full_finished-full_started);
   }

   g_poll_write_us[writer][trial-1]=write_total/POLL_APPEND_REPEATS;
   g_poll_full_us[writer][trial-1]=full_total/POLL_APPEND_REPEATS;
   return true;
}

bool RunFirstFileScenario(const int writer,const int trial,
                          const string &header[])
{
   string filename=StringFormat("first_%s_trial_%d.csv",WriterName(writer),trial);
   string relative_path=TestPath(filename);

   if(!RemoveOwnedFile(relative_path))
      return false;

   ulong full_started=GetMicrosecondCount();
   int handle=OpenCommonAppend(relative_path,writer);
   if(handle==INVALID_HANDLE)
      return false;

   ulong write_started=GetMicrosecondCount();
   bool ok=WriteHeaderIfNew(handle,writer,header);

   string row[25];
   FillTickRow(1,1,1,row);
   if(ok)
      ok=WriteRow(handle,writer,row);

   ulong write_finished=GetMicrosecondCount();
   FileFlush(handle);
   FileClose(handle);
   ulong full_finished=GetMicrosecondCount();

   if(!ok)
   {
      PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=first_file writer=%s trial=%d error=%d",
                  WriterName(writer),trial,GetLastError());
      return false;
   }

   g_first_write_us[writer][trial-1]=write_finished-write_started;
   g_first_full_us[writer][trial-1]=full_finished-full_started;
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

void PrintBatchSummary(const int row_index,const int row_count)
{
   ulong bw0=g_batch_write_us[row_index][0][0];
   ulong bw1=g_batch_write_us[row_index][0][1];
   ulong bw2=g_batch_write_us[row_index][0][2];
   ulong bf0=g_batch_full_us[row_index][0][0];
   ulong bf1=g_batch_full_us[row_index][0][1];
   ulong bf2=g_batch_full_us[row_index][0][2];

   ulong lw0=g_batch_write_us[row_index][1][0];
   ulong lw1=g_batch_write_us[row_index][1][1];
   ulong lw2=g_batch_write_us[row_index][1][2];
   ulong lf0=g_batch_full_us[row_index][1][0];
   ulong lf1=g_batch_full_us[row_index][1][1];
   ulong lf2=g_batch_full_us[row_index][1][2];

   PrintFormat("CSV_LIFECYCLE_BATCH rows=%d repeats=%d binary_write_trials=%I64u/%I64u/%I64u binary_write_median=%I64u binary_full_trials=%I64u/%I64u/%I64u binary_full_median=%I64u legacy_write_trials=%I64u/%I64u/%I64u legacy_write_median=%I64u legacy_full_trials=%I64u/%I64u/%I64u legacy_full_median=%I64u",
      row_count,BATCH_REPEATS,
      bw0,bw1,bw2,Median3(bw0,bw1,bw2),
      bf0,bf1,bf2,Median3(bf0,bf1,bf2),
      lw0,lw1,lw2,Median3(lw0,lw1,lw2),
      lf0,lf1,lf2,Median3(lf0,lf1,lf2));
}

void PrintPollSummary()
{
   ulong bw0=g_poll_write_us[0][0];
   ulong bw1=g_poll_write_us[0][1];
   ulong bw2=g_poll_write_us[0][2];
   ulong bf0=g_poll_full_us[0][0];
   ulong bf1=g_poll_full_us[0][1];
   ulong bf2=g_poll_full_us[0][2];

   ulong lw0=g_poll_write_us[1][0];
   ulong lw1=g_poll_write_us[1][1];
   ulong lw2=g_poll_write_us[1][2];
   ulong lf0=g_poll_full_us[1][0];
   ulong lf1=g_poll_full_us[1][1];
   ulong lf2=g_poll_full_us[1][2];

   PrintFormat("CSV_LIFECYCLE_POLL appends_per_trial=%d binary_write_avg_trials=%I64u/%I64u/%I64u binary_write_median=%I64u binary_full_avg_trials=%I64u/%I64u/%I64u binary_full_median=%I64u legacy_write_avg_trials=%I64u/%I64u/%I64u legacy_write_median=%I64u legacy_full_avg_trials=%I64u/%I64u/%I64u legacy_full_median=%I64u",
      POLL_APPEND_REPEATS,
      bw0,bw1,bw2,Median3(bw0,bw1,bw2),
      bf0,bf1,bf2,Median3(bf0,bf1,bf2),
      lw0,lw1,lw2,Median3(lw0,lw1,lw2),
      lf0,lf1,lf2,Median3(lf0,lf1,lf2));
}

void PrintFirstSummary()
{
   ulong bw0=g_first_write_us[0][0];
   ulong bw1=g_first_write_us[0][1];
   ulong bw2=g_first_write_us[0][2];
   ulong bf0=g_first_full_us[0][0];
   ulong bf1=g_first_full_us[0][1];
   ulong bf2=g_first_full_us[0][2];

   ulong lw0=g_first_write_us[1][0];
   ulong lw1=g_first_write_us[1][1];
   ulong lw2=g_first_write_us[1][2];
   ulong lf0=g_first_full_us[1][0];
   ulong lf1=g_first_full_us[1][1];
   ulong lf2=g_first_full_us[1][2];

   PrintFormat("CSV_LIFECYCLE_FIRST_FILE binary_write_trials=%I64u/%I64u/%I64u binary_write_median=%I64u binary_full_trials=%I64u/%I64u/%I64u binary_full_median=%I64u legacy_write_trials=%I64u/%I64u/%I64u legacy_write_median=%I64u legacy_full_trials=%I64u/%I64u/%I64u legacy_full_median=%I64u",
      bw0,bw1,bw2,Median3(bw0,bw1,bw2),
      bf0,bf1,bf2,Median3(bf0,bf1,bf2),
      lw0,lw1,lw2,Median3(lw0,lw1,lw2),
      lf0,lf1,lf2,Median3(lf0,lf1,lf2));
}

void OnStart()
{
   string tick_header[25];
   string poll_header[25];
   FillTickHeader(tick_header);
   FillPollHeader(poll_header);

   g_base_tick_msc=StringToInteger("1794906000000");

   int row_counts[ROW_CASES]={1,3,8,10,100,4624};
   bool ok=true;

   PrintFormat("CSV_LIFECYCLE_START root=%s trials=%d batch_repeats=%d poll_appends=%d",
      TEST_ROOT,TRIAL_COUNT,BATCH_REPEATS,POLL_APPEND_REPEATS);
   PrintFormat("CSV_LIFECYCLE_COMMON_ROOT=%s",
      TerminalInfoString(TERMINAL_COMMONDATA_PATH));

   // Create only the dedicated benchmark subfolder under Common\\Files.
   // Never clean or mutate a parent/shared directory.
   if(!FolderCreate(TEST_ROOT,FILE_COMMON))
   {
      PrintFormat("CSV_LIFECYCLE_STATUS=FAIL stage=folder_create path=%s error=%d",
                  TEST_ROOT,GetLastError());
      Print("CSV_LIFECYCLE_STATUS=FAIL");
      return;
   }

   for(int row_index=0;row_index<ROW_CASES && ok;row_index++)
   {
      for(int trial=1;trial<=TRIAL_COUNT && ok;trial++)
      {
         int first_writer=(row_index+trial)%WRITER_COUNT;

         for(int offset=0;offset<WRITER_COUNT && ok;offset++)
         {
            int writer=(first_writer+offset)%WRITER_COUNT;
            ok=RunTickBatchScenario(row_index,row_counts[row_index],
                                    writer,trial,tick_header);
         }
      }

      if(ok)
         PrintBatchSummary(row_index,row_counts[row_index]);
   }

   for(int trial=1;trial<=TRIAL_COUNT && ok;trial++)
   {
      int first_writer=trial%WRITER_COUNT;
      for(int offset=0;offset<WRITER_COUNT && ok;offset++)
      {
         int writer=(first_writer+offset)%WRITER_COUNT;
         ok=RunPollMetricScenario(writer,trial,poll_header);
      }
   }

   if(ok)
      PrintPollSummary();

   for(int trial=1;trial<=TRIAL_COUNT && ok;trial++)
   {
      int first_writer=trial%WRITER_COUNT;
      for(int offset=0;offset<WRITER_COUNT && ok;offset++)
      {
         int writer=(first_writer+offset)%WRITER_COUNT;
         ok=RunFirstFileScenario(writer,trial,tick_header);
      }
   }

   if(ok)
      PrintFirstSummary();

   if(ok)
      Print("CSV_LIFECYCLE_STATUS=WRITE_PASS");
   else
      Print("CSV_LIFECYCLE_STATUS=FAIL");
}
