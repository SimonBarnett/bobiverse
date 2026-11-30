// FR #9977: drain run-dir outbox via AgentIrcSession.SendAsync (shop channel only).
using System.Text;
using Bobiverse.AgentIrc;

namespace Bobiverse.WorkerNet;

internal static class OutboxDrainAgentIrc
{
    internal static int DrainOnce(
        string outboxPath,
        AgentIrcSession session,
        string shopChannel,
        BusyBookkeeping busy,
        Action<string> log,
        CancellationToken cancellationToken = default)
    {
        if (!session.IsJoined)
        {
            return 0;
        }

        var shop = shopChannel.Trim();
        if (shop.Length > 0 && shop[0] != '#')
        {
            shop = "#" + WorkerJoinChannels.NormalizeMachineId(shop);
        }
        EnsureOutboxCopy(outboxPath);
        var tmp = outboxPath + ".sending";
        if (!TryMoveAside(outboxPath, tmp))
        {
            return 0;
        }

        EnsureOutboxCopy(outboxPath);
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

                if (string.IsNullOrWhiteSpace(target))
                {
                    target = shop;
                }

                if (!string.Equals(target, shop, StringComparison.OrdinalIgnoreCase))
                {
                    log($"outbox: refused PRIVMSG to '{target}' (seat may only speak in {shop})");
                    continue;
                }

                try
                {
                    session.SendAsync(target, payload, cancellationToken).GetAwaiter().GetResult();
                }
                catch (Exception ex)
                {
                    log($"outbox: send failed ({ex.GetType().Name})");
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

            RestoreUnsent(outboxPath, unsent);
        }

        return sent;
    }

    private static void EnsureOutboxCopy(string path) => OutboxDrain.EnsureOutbox(path);

    private static bool TryMoveAside(string outboxPath, string tmp)
    {
        for (var i = 0; i < 6; i++)
        {
            try
            {
                if (File.Exists(tmp))
                {
                    File.Delete(tmp);
                }

                File.Move(outboxPath, tmp);
                return true;
            }
            catch (IOException)
            {
                Thread.Sleep(20 * (i + 1));
            }
        }

        return false;
    }

    private static void RestoreUnsent(string outboxPath, List<string> unsent)
    {
        OutboxDrain.EnsureOutbox(outboxPath);
        if (unsent.Count == 0)
        {
            return;
        }

        try
        {
            var prev = File.Exists(outboxPath) ? File.ReadAllText(outboxPath, Encoding.UTF8) : "";
            var body = string.Join('\n', unsent) + '\n' + prev;
            File.WriteAllText(outboxPath, body, new UTF8Encoding(encoderShouldEmitUTF8Identifier: false));
        }
        catch
        {
            OutboxDrain.EnsureOutbox(outboxPath);
        }
    }
}