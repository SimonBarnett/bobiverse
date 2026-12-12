using AgentBase;
using Xunit;

namespace AgentBase.Tests;

public class AgentLookupTests
{
    const string Fixture = """
        {
          "mcpCatalog": [
            {"id": "bob", "label": "Bob skill-dag"},
            {"id": "plan", "label": "Plan"},
            {"id": "priority", "label": "Priority"},
            {"id": "jeeves", "label": "Jeeves"}
          ],
          "agents": [
            {
              "agent": "Bob",
              "cli": "Grok Build",
              "model": "composer-2.5",
              "context": "256",
              "effort": "low",
              "mcps": {"bob-mcp": true, "plan-mcp": false, "priority-mcp": false, "jeeves-mcp": false}
            }
          ]
        }
        """;

    [Fact]
    public void Resolves_row_and_mcps_on_only()
    {
        var r = AgentLookup.Resolve(Fixture, "Bob");
        Assert.True(r.Ok);
        Assert.Equal("composer-2.5", r.Model);
        Assert.Equal("256", r.Context);
        Assert.Equal("low", r.Effort);
        Assert.Single(r.McpsOn);
        Assert.Equal("bob-mcp", r.McpsOn[0]);
    }

    [Fact]
    public void Empty_agent_name_does_not_invent_defaults()
    {
        var r = AgentLookup.Resolve(Fixture, "");
        Assert.False(r.Ok);
        Assert.Empty(r.Model);
    }

    [Fact]
    public void Unknown_agent_does_not_invent_defaults()
    {
        var r = AgentLookup.Resolve(Fixture, "Missing");
        Assert.False(r.Ok);
        Assert.Empty(r.Model);
    }
}