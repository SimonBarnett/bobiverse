/* BOBAIRC_SEND_POST - POST one JSON body to https://bob.ntsa.uk/bob/v1/airc/<kind> */

:KIND = '';
:BODY = '';
:ASKURL = '';
:RESPONSE = '';
:MSGFILE = '';
:LINK = '';
:PARSEMSG = '';
:PAR1 = '';

SELECT SQL.TMPFILE INTO :RESPONSE, :MSGFILE, :LINK FROM DUMMY;
SELECT STRCAT('https://bob.ntsa.uk/bob/v1/airc', :KIND) INTO :ASKURL FROM DUMMY;
EXECUTE WSCLIENT :ASKURL, :BODY, :RESPONSE,
'-method', 'POST',
'-content', 'application/json',
'-msg', :MSGFILE,
'-timeout', '30000';
:PAR1 = '';
EXECUTE XMLPARSE :RESPONSE, :LINK, 0, :PARSEMSG, '', 'Y';
LINK INTERFXMLTAGS TO :LINK;
SELECT VALUE INTO :PAR1 FROM INTERFXMLTAGS WHERE TAG = 'error';
UNLINK INTERFXMLTAGS;
