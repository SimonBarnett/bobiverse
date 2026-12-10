using System.Text.Json;
using System.Text.Json.Serialization;

namespace Bobiverse.AgentBase;

public static class AgentWeightsJson
{
    private static readonly JsonSerializerOptions Options = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.CamelCase,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    public static string SerializeLookupResult(AgentWeightsRow? row)
    {
        if (row is null)
        {
            return "{\"found\":false}";
        }

        var dto = new LookupDto
        {
            Found = true,
            Agent = row.Agent,
            Model = row.Model,
            Context = row.Context,
            Effort = row.Effort,
            Mcps = row.McpsOn,
        };
        return JsonSerializer.Serialize(dto, Options);
    }

    private sealed class LookupDto
    {
        public bool Found { get; init; }
        public string? Agent { get; init; }
        public string? Model { get; init; }
        public string? Context { get; init; }
        public string? Effort { get; init; }
        public IReadOnlyList<string>? Mcps { get; init; }
    }
}