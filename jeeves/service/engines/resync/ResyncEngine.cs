using Jeeves.Contracts;
using Jeeves.Engine.Queue;

namespace Jeeves.Engine.Resync;

public sealed class ResyncEngine : IResyncEngine
{
    readonly QueueEngine _queue;
    public ResyncEngine(QueueEngine queue) => _queue = queue;

    public (int Unaccepted, int Accepted, int Purged) Run()
    {
        var purged = _queue.PurgeIgnored();
        foreach (var row in _queue.Rows.Where(r => r.Labels.Contains("item-focus") && r.Labels.Contains("repo-focus")))
        {
            _queue.RemoveFocus(row.Repo, row.Number);
        }
        var counts = _queue.Counts();
        return (counts.Unaccepted, counts.Accepted, purged);
    }
}
