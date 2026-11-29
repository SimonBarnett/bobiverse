// FR #9805: atomic outbox drain + agent !bored refuse (parity with Python drain_outbox).
using System.Text;

namespace Bobiverse.WorkerNet;

internal static class OutboxDrain
{
    internal static void EnsureOutbox(string path)
    {
        var p = path ?? "";
        if (p.Length == 0)
        {
            return;
        }

        try
        {
            var dir = Path.GetDirectoryName(p);
            if (!string.IsNullOrEmpty(dir))
            {
                Directory.CreateDirectory(dir);
            }

            if (!File.Exists(p))
            {
                File.WriteAllText(p, "", new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
            }
        }
        catch
        {
            /* ignore */
        }
    }

    /// <summary>Move outbox aside, send lines to IRC, recreate empty outbox. Returns lines sent.</summary>
    internal static int DrainOnce(
        string outboxPath,
        IrcSeat seat,
        BusyBookkeeping busy,
        Action<string> log)
    {
        EnsureOutbox(outboxPath);
        if (!File.Exists(outboxPath))
        {
            return 0;
        }

        var tmp = outboxPath + ".sending";
        var moved = false;
        for (var i = 0; i < 6; i++)
        {
            try
            {
                if (File.Exists(tmp))
                {
                    File.Delete(tmp);
                }

                File.Move(outboxPath, tmp);
                moved = true;
                break;
            }
            catch (IOException)
            {
                Thread.Sleep(20 * (i + 1));
            }
        }

        if (!moved)
        {
            return 0;
        }

        EnsureOutbox(outboxPath);
        var sent = 0;
        var unsent = new List<string>();
        try
        {
            var text = File.ReadAllText(tmp, Encoding.UTF8);
            foreach (var raw in text.Split('\n', '\r'))
            {
                var ln = raw.Trim();
                if (ln.Length == 0)
                {
                    continue;
                }

                OutboxWire.TryParsePrivMsg(ln, out var target, out var payload);
                if (OutboxWire.IsBored(payload))
                {
                    log("outbox: refused agent-written !bored (the exe posts it)");
                    continue;
                }

                var refuse = busy.AckRefuseReason(payload);
                if (refuse is not null)
                {
                    log($"outbox: dropped {refuse} ({payload.Length} chars)");
                    busy.OnPayload(payload);
                    continue;
                }

                var shop = seat.ShopChannel;
                if (string.IsNullOrWhiteSpace(target))
                {
                    target = shop;
                }

                if (!seat.Say(target, payload))
                {
                    unsent.Add(ln);
                    if (OutboxWire.IsAck(payload) || OutboxWire.IsDone(payload) || OutboxWire.IsFree(payload))
                    {
                        busy.OnPayload(payload);
                    }

                    continue;
                }

                sent++;
                log($"outbox: sent PRIVMSG {target} ({payload.Length} chars)");
                busy.OnPayload(payload);
            }
        }
        finally
        {
            try
            {
                File.Delete(tmp);
            }
            catch
            {
                /* ignore */
            }

            if (unsent.Count > 0)
            {
                try
                {
                    var prev = File.Exists(outboxPath) ? File.ReadAllText(outboxPath, Encoding.UTF8) : "";
                    var body = string.Join('\n', unsent) + '\n' + prev;
                    File.WriteAllText(outboxPath, body, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
                }
                catch
                {
                    EnsureOutbox(outboxPath);
                }
            }
            else
            {
                EnsureOutbox(outboxPath);
            }
        }

        return sent;
    }
}