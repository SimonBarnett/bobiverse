using System.Reflection;
using System.Text;
using Bobiverse.AgentIrc.ConsumerFixture;

namespace Bobiverse.AgentIrc.Tests;

[Trait("Category", "ConsumerContract")]
public sealed class ConsumerContractTests
{
    [Fact]
    public async Task Host_join_callback_then_send_matches_contract()
    {
        var fake = new FakeIrcWebSocket();
        fake.EnqueueServerFrame(":ergo 001 seat :Welcome");
        fake.EnqueueServerFrame(":seat!u@h JOIN #redqueen-cloud1");

        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        await using var session = new AgentIrcSession(opt, fake);
        ConsumerContractHost.WireJoinCallback(session, () => new[] { "#redqueen-cloud1" });
        await session.ConnectWithRetriesAsync();

        await session.SendAsync("#redqueen-cloud1", "contract-ping");
        Assert.Contains(fake.SentFrames, f => f == "JOIN #redqueen-cloud1");
        Assert.Contains(fake.SentFrames, f => f == "PRIVMSG #redqueen-cloud1 :contract-ping");
    }

    [Fact]
    public async Task Send_before_join_surfaces_not_joined_exception()
    {
        var opt = new AgentIrcSessionOptions { Nick = "seat" };
        await using var session = new AgentIrcSession(opt, new FakeIrcWebSocket());
        ConsumerContractHost.WireJoinCallback(session, () => new[] { "#a" });
        await Assert.ThrowsAsync<AgentIrcNotJoinedException>(() => session.SendAsync("#a", "early"));
    }

    [Fact]
    public void Public_api_surface_includes_session_send_and_join_provider()
    {
        var asm = typeof(AgentIrcSession).Assembly;
        var session = asm.GetType(typeof(AgentIrcSession).FullName!, throwOnError: true)!;
        Assert.NotNull(session.GetProperty(nameof(AgentIrcSession.JoinChannelProvider), BindingFlags.Public | BindingFlags.Instance));
        Assert.NotNull(session.GetMethod(nameof(AgentIrcSession.SendAsync), BindingFlags.Public | BindingFlags.Instance));
        Assert.NotNull(session.GetMethod(nameof(AgentIrcSession.ConnectWithRetriesAsync), BindingFlags.Public | BindingFlags.Instance));
        Assert.Contains(asm.GetExportedTypes(), t => t == typeof(AgentIrcSessionOptions));
        Assert.Contains(asm.GetExportedTypes(), t => t == typeof(AgentIrcNotJoinedException));
    }

    [Fact]
    public void Consumer_fixture_references_public_dll_only()
    {
        var fixtureAsm = typeof(ConsumerContractHost).Assembly;
        Assert.Equal("AgentIrc.ConsumerFixture", fixtureAsm.GetName().Name);
        var refs = fixtureAsm.GetReferencedAssemblies().Select(a => a.Name).ToList();
        Assert.Contains("AgentIrc", refs);
        Assert.DoesNotContain("AgentIrc.Tests", refs);
        Assert.NotNull(typeof(ConsumerContractHost).GetMethod(nameof(ConsumerContractHost.ConnectAndSendAsync)));
    }

    [Fact]
    public void Agentirc_consumer_doc_exists_and_readme_pack_links_it()
    {
        var root = RepoRootFinder.Find();
        var doc = Path.Combine(root, "bob", "docs", "agentirc-consumer.md");
        Assert.True(File.Exists(doc), doc);
        var readme = File.ReadAllText(Path.Combine(root, "README.md"), Encoding.UTF8);
        Assert.Contains("agentirc-consumer.md", readme, StringComparison.Ordinal);
    }

    private static class RepoRootFinder
    {
        public static string Find()
        {
            var dir = new DirectoryInfo(AppContext.BaseDirectory);
            while (dir is not null)
            {
                if (File.Exists(Path.Combine(dir.FullName, "README.md"))
                    && Directory.Exists(Path.Combine(dir.FullName, "bob", "dotnet", "AgentIrc")))
                {
                    return dir.FullName;
                }

                dir = dir.Parent;
            }

            throw new InvalidOperationException("bobiverse repo root not found from test output dir.");
        }
    }
}