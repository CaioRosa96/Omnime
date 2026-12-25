using System.Reflection;

namespace Ace.Services.Tests;

public sealed class ServicesAssemblyTests
{
    [Fact]
    public void AceServices_AssemblyCarregaComSucesso()
    {
        var assembly = Assembly.Load("Ace.Services");

        Assert.Equal("Ace.Services", assembly.GetName().Name);
    }
}
