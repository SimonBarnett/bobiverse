namespace Bobiverse.AgentBase;

/// <summary>Weights row for one fleet agent from GET /bob/v1/models.</summary>
public sealed class AgentWeightsRow
{
    public AgentWeightsRow(
        string agent,
        string model,
        string context,
        string effort,
        IReadOnlyList<string> mcpsOn)
    {
        Agent = agent;
        Model = model;
        Context = context;
        Effort = effort;
        McpsOn = mcpsOn;
    }

    public string Agent { get; }
    public string Model { get; }
    public string Context { get; }
    public string Effort { get; }
    public IReadOnlyList<string> McpsOn { get; }
}