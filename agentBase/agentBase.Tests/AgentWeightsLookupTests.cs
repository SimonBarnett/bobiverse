using System.Net;
using System.Text;
using Bobiverse.AgentBase;
using Xunit;

namespace Bobiverse.AgentBase.Tests;

public sealed class AgentWeightsLookupTests
{
    private static byte[] LoadFixture(string name)
    {
        var dir = AppContext.BaseDirectory;
        var path = Path.Combine(dir, "Fixtures", name);
        return File.ReadAllBytes(path);
    }

    [Theory]
    [InlineData("")]
    [InlineData("   ")]
  [InlineData(null)]
    public void Empty_agent_name_is_not_found(string? agentName)
    {
        var json = LoadFixture("models-document.json");
        Assert.False(AgentWeightsLookup.TryLookup(agentName ?? "", json, out var row));
        Assert.Null(row);
    }

    [Fact]
    public void Unknown_agent_does_not_invent_defaults()
    {
        var json = LoadFixture("models-document.json");
        Assert.False(AgentWeightsLookup.TryLookup("NotARealAgent", json, out var row));
        Assert.Null(row);
    }

    [Fact]
    public void Plan_row_matches_fixture_without_inventing_fields()
    {
        var json = LoadFixture("models-document.json");
        Assert.True(AgentWeightsLookup.TryLookup("Plan", json, out var row));
        Assert.NotNull(row);
        Assert.Equal("grok-test-model", row.Model);
        Assert.Equal("256", row.Context);
        Assert.Equal("high", row.Effort);
        Assert.Equal(new[] { "bob", "plan" }, row.McpsOn);
    }

    [Fact]
    public void Missing_mcps_key_means_off()
    {
        const string doc = """
            {"agents":[{"agent":"X","cli":"Grok Build","model":"m","context":"256","effort":"low","mcps":{"bob":true}}]}
            """;
        Assert.True(AgentWeightsLookup.TryLookup("X", Encoding.UTF8.GetBytes(doc), out var row));
        Assert.Equal(new[] { "bob" }, row!.McpsOn);
    }

    [Fact]
    public void Row_with_empty_model_returns_empty_strings_not_defaults()
    {
        var json = LoadFixture("models-document.json");
        Assert.True(AgentWeightsLookup.TryLookup("Jeeves", json, out var row));
        Assert.NotNull(row);
        Assert.Equal("", row.Model);
        Assert.Equal("", row.Context);
        Assert.Equal("", row.Effort);
        Assert.Equal(new[] { "jeeves" }, row.McpsOn);
    }

    [Fact]
    public async Task Stub_get_returns_fixture_payload()
    {
        var expected = LoadFixture("models-document.json");
        var handler = new StubHandler(expected);
        using var client = new HttpClient(handler) { BaseAddress = new Uri("https://example.test/") };
        var fetcher = new HttpModelsDocumentFetcher(client, new Uri("https://example.test/bob/v1/models"));
        var payload = await fetcher.GetModelsDocumentAsync();
        Assert.True(AgentWeightsLookup.TryLookup("Plan", payload, out var row));
        Assert.Equal("high", row!.Effort);
        Assert.Equal(1, handler.CallCount);
    }

    private sealed class StubHandler : HttpMessageHandler
    {
        private readonly byte[] _body;
        public int CallCount { get; private set; }

        public StubHandler(byte[] body) => _body = body;

        protected override Task<HttpResponseMessage> SendAsync(
            HttpRequestMessage request,
            CancellationToken cancellationToken)
        {
            CallCount++;
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK)
            {
                Content = new ByteArrayContent(_body),
            });
        }
    }
}