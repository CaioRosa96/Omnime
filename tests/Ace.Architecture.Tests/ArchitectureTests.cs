using System.Reflection;
using Ace.Adapters.Persistence;
using Ace.Domain;
using Ace.Ports;

namespace Ace.Architecture.Tests;

public sealed class ArchitectureTests
{
    private static Assembly LoadAssembly(string name) => Assembly.Load(name);

    private static string[] GetReferencedNames(Assembly assembly) =>
        assembly.GetReferencedAssemblies().Select(a => a.Name ?? string.Empty).ToArray();

    [Fact]
    public void AceDomain_NaoDeveReferenciarOutrasCamadasOuInfraestrutura()
    {
        var refs = GetReferencedNames(typeof(MediaIdentity).Assembly);

        Assert.DoesNotContain(refs, r => r.StartsWith("Ace.", StringComparison.Ordinal));
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("System.Net.Http", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("Avalonia", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AcePorts_DeveReferenciarApenasAceDomain()
    {
        var refs = GetReferencedNames(typeof(IRepositoryPort).Assembly);
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).ToArray();

        Assert.Equal(["Ace.Domain"], aceRefs);
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("Avalonia", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AceServices_DeveReferenciarApenasDomainEPorts()
    {
        var refs = GetReferencedNames(LoadAssembly("Ace.Services"));
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).Order().ToArray();

        Assert.All(aceRefs, r => Assert.True(r is "Ace.Domain" or "Ace.Ports", $"Referência proibida: {r}"));
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("System.Net.Http", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("Avalonia", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AcePresentation_DeveReferenciarApenasDomainEPorts()
    {
        var refs = GetReferencedNames(LoadAssembly("Ace.Presentation"));
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).Order().ToArray();

        Assert.All(aceRefs, r => Assert.True(r is "Ace.Domain" or "Ace.Ports", $"Referência proibida: {r}"));
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("System.Net.Http", StringComparison.OrdinalIgnoreCase));
        Assert.DoesNotContain(refs, r => r.Contains("Avalonia", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AceAdaptersPersistence_NaoDeveReferenciarIntegracoesSystemOuDesktop()
    {
        var refs = GetReferencedNames(typeof(SqliteRepository).Assembly);
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).ToArray();

        Assert.DoesNotContain("Ace.Adapters.Integrations", aceRefs);
        Assert.DoesNotContain("Ace.Adapters.System", aceRefs);
        Assert.DoesNotContain("Ace.Desktop", aceRefs);
        Assert.DoesNotContain("ACE", aceRefs);
        Assert.DoesNotContain("Ace.Services", aceRefs);
    }

    [Fact]
    public void AceAdaptersIntegrations_NaoDeveReferenciarServicesPersistenceOuDesktop()
    {
        var refs = GetReferencedNames(LoadAssembly("Ace.Adapters.Integrations"));
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).ToArray();

        Assert.All(aceRefs, r => Assert.True(r is "Ace.Domain" or "Ace.Ports", $"Referência proibida: {r}"));
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AceAdaptersSystem_NaoDeveReferenciarServicesPersistenceIntegrationsOuDesktop()
    {
        var refs = GetReferencedNames(LoadAssembly("Ace.Adapters.System"));
        var aceRefs = refs.Where(r => r.StartsWith("Ace.", StringComparison.Ordinal)).ToArray();

        Assert.All(aceRefs, r => Assert.True(r is "Ace.Domain" or "Ace.Ports", $"Referência proibida: {r}"));
        Assert.DoesNotContain(refs, r => r.Contains("Sqlite", StringComparison.OrdinalIgnoreCase));
    }

    [Fact]
    public void AcePresentationEDesktop_DevemRespeitarTetoDeLinhasPorArquivo()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir is not null && !File.Exists(Path.Combine(dir.FullName, "ACE.sln")))
        {
            dir = dir.Parent;
        }
        Assert.NotNull(dir);

        string[] pastasAlvo =
        [
            Path.Combine(dir!.FullName, "src", "Ace.Presentation"),
            Path.Combine(dir.FullName, "src", "Ace.Desktop"),
        ];

        var violacoes = new List<string>();
        foreach (var pasta in pastasAlvo)
        {
            foreach (var arq in Directory.EnumerateFiles(pasta, "*.*", SearchOption.AllDirectories))
            {
                if (arq.Contains($"{Path.DirectorySeparatorChar}bin{Path.DirectorySeparatorChar}", StringComparison.OrdinalIgnoreCase)
                    || arq.Contains($"{Path.DirectorySeparatorChar}obj{Path.DirectorySeparatorChar}", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                if (!arq.EndsWith(".cs", StringComparison.OrdinalIgnoreCase)
                    && !arq.EndsWith(".axaml", StringComparison.OrdinalIgnoreCase))
                {
                    continue;
                }
                var linhas = File.ReadAllLines(arq).Length;
                if (linhas > 250)
                {
                    violacoes.Add($"{Path.GetRelativePath(dir.FullName, arq)}: {linhas} linhas");
                }
            }
        }

        Assert.True(violacoes.Count == 0, $"Arquivos acima de 250 linhas: {string.Join("; ", violacoes)}");
    }
}
