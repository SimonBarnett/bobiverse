using System.Composition;
using Bobiverse.AgentBase;

namespace Bobiverse.SeatWorker;

[Export(typeof(IBobWeights))]
public sealed class WebBobWeights : IBobWeights
{
    public BaseAgent? Bob() => BaseAgent.Load("Bob");
}
