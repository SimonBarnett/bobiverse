// Echo stdin lines for AgentIrc FR #9975 integration tests.
while (Console.ReadLine() is { } line)
{
    Console.WriteLine("IN:" + line);
    Console.Out.Flush();
}