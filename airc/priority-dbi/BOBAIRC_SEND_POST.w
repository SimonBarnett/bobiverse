/* BOBAIRC_SEND_POST - POST one JSON body to https://bob.ntsa.uk/bob/v1/airc/<kind> */

:KIND = '';
:BODY = '';
:GOTERR = '';
:URL = '';
:RESP = '';
:MSG = '';
:PARSETAB = '';
:PARSEMSG = '';

SELECT SQL.TMPFILE INTO :RESP, :MSG FROM DUMMY;

SELECT STRCAT('https://bob.ntsa.uk/bob/v1/airc/', :KIND) INTO :URL FROM DUMMY;

EXECUTE WSCLIENT :URL, :BODY, :RESP,
  '-method', 'POST',
  '-content', 'application/json',
  '-timeout', '30000',
  '-msg', :MSG;

SELECT SQL.TMPFILE INTO :PARSETAB FROM DUMMY;
SELECT '' INTO :GOTERR FROM DUMMY;
EXECUTE XMLPARSE :RESP, :PARSETAB, 0, :PARSEMSG, 'error', 'Y';
SELECT LEFT(TRIM(:PARSEMSG), 64) INTO :GOTERR FROM DUMMY;