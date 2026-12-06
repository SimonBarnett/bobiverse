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
        _queue.PruneRedundantItemFocus();
        var counts = _queue.Counts();
        return (counts.Unaccepted, counts.Accepted, purged);
    }
}
