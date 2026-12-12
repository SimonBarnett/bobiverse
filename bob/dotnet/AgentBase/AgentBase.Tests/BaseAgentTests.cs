using Bobiverse.AgentBase;

namespace AgentBase.Tests;

public class BaseAgentTests
{
    const string Doc = """
        {"agents":[
          {"agent":"Plan","cli":"Grok Build","model":"grok-4.7","context":"256","effort":"low","mcps":{"plan-mcp":true,"bob-mcp":false}},
          {"agent":"Jeeves","model":"grok-4.7","context":"256","effort":"low","mcps":{"bob-mcp":true},"mcpInfo":{"bob-mcp":{"name":"Bob","url":"https://catalog.example/bob-mcp","description":"Bob fleet skills"}}},
          {"agent":"Priority","cli":"Grok Build","model":"grok-4.7","context":"","effort":""}
        ]}
        """;

    [Fact]
    public void Match_is_case_insensitive_on_agent_name()
    {
        BaseAgent? row = BaseAgent.Parse(Doc, "plan");
        Assert.NotNull(row);
        Assert.Equal("grok-4.7", row!.Model);
        Assert.Equal("256", row.Context);
        Assert.Equal("low", row.Effort);
        Assert.Equal(new[] { "plan-mcp" }, row.EnabledMcps);
    }

    [Fact]
    public void Missing_agent_returns_null()
    {
        Assert.Null(BaseAgent.Parse(Doc, "Copilot"));
    }

    [Fact]
    public void Absent_mcps_object_stays_null()
    {
        BaseAgent? row = BaseAgent.Parse(Doc, "Priority");
        Assert.NotNull(row);
        Assert.Null(row!.EnabledMcps);
    }

    [Fact]
    public void Jeeves_enables_only_true_ids()
    {
        BaseAgent? row = BaseAgent.Parse(Doc, "Jeeves");
        Assert.Equal(new[] { "bob-mcp" }, row!.EnabledMcps);
        Assert.Equal("https://catalog.example/bob-mcp", row.UrlFor("bob-mcp"));
        Assert.Contains("https://catalog.example/bob-mcp", row.HostsSentence());
        Assert.DoesNotContain("bob-mcp.ntsa.uk", row.HostsSentence());
    }
}
