#ifndef JOLLA_CSV_WRITER_MQH
#define JOLLA_CSV_WRITER_MQH

// Lossless comma-delimited CSV serialization for MQL5.
//
// The caller owns the file handle and must open it in FILE_BIN mode.
// Rows are converted to UTF-8 bytes explicitly so the platform does not
// inject delimiters or normalize embedded CR/LF characters.


string JollaCsvLongText(const long value)
{
   return IntegerToString(value);
}

string JollaCsvBoolText(const bool value)
{
   return (value ? "true" : "false");
}

bool JollaCsvFieldNeedsQuotes(const string value)
{
   return (StringFind(value,",")>=0 ||
           StringFind(value,"\"")>=0 ||
           StringFind(value,"\r")>=0 ||
           StringFind(value,"\n")>=0);
}

bool JollaCsvFieldContainsNul(const string value)
{
   int length=StringLen(value);
   for(int i=0;i<length;i++)
   {
      if(StringGetCharacter(value,i)==0)
         return true;
   }
   return false;
}

string JollaCsvEncodeField(const string value)
{
   string encoded=value;
   StringReplace(encoded,"\"","\"\"");

   if(JollaCsvFieldNeedsQuotes(value))
      encoded="\""+encoded+"\"";

   return encoded;
}

bool JollaCsvSerializeRow(const string &fields[],string &record)
{
   int count=ArraySize(fields);
   if(count<=0)
   {
      record="";
      return false;
   }

   record="";
   for(int i=0;i<count;i++)
   {
      // NUL is not valid in this text CSV contract. Reject rather than emit
      // a byte that downstream text parsers may truncate or reinterpret.
      if(JollaCsvFieldContainsNul(fields[i]))
      {
         record="";
         return false;
      }

      if(i>0)
         record+=",";

      record+=JollaCsvEncodeField(fields[i]);
   }

   record+="\r\n";
   return true;
}

bool JollaCsvWriteRow(const int file_handle,const string &fields[])
{
   if(file_handle==INVALID_HANDLE)
      return false;

   string record;
   if(!JollaCsvSerializeRow(fields,record))
      return false;

   uchar utf8_bytes[];
   int copied=StringToCharArray(record,utf8_bytes,0,WHOLE_ARRAY,CP_UTF8);

   // WHOLE_ARRAY copies the terminal NUL too. It is not part of a CSV row.
   if(copied<=1 || ArraySize(utf8_bytes)<copied)
      return false;

   int payload_bytes=copied-1;
   uint written=FileWriteArray(file_handle,utf8_bytes,0,payload_bytes);

   return (written==(uint)payload_bytes);
}

#endif // JOLLA_CSV_WRITER_MQH
