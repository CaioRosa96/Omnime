using System.Security.Cryptography;
using System.Text;

namespace Ace.Adapters.System;

/// <summary>Geração de senha segura e hash PBKDF2-HMAC-SHA512 compatível com qBittorrent 4.x/5.x.</summary>
public static class QBittorrentPbkdf2
{
    public const int Pbkdf2Iteracoes = 100_000;
    public const int Pbkdf2SaltBytes = 16;
    public const int Pbkdf2KeyBytes = 64;
    private const string PrefixoQt = "@ByteArray(";
    private const string SufixoQt = ")";

    /// <summary>Gera senha aleatória URL-safe criptograficamente forte para a WebUI isolada.</summary>
    public static string GerarSenhaWebUi(int tamanhoBytes = 24)
    {
        var bytes = RandomNumberGenerator.GetBytes(Math.Max(16, tamanhoBytes));
        return Convert.ToBase64String(bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_');
    }

    /// <summary>Deriva hash PBKDF2-HMAC-SHA512 no formato nativo WebUI\Password_PBKDF2 do qBittorrent.</summary>
    public static string GerarHashPbkdf2(string senha, byte[]? salt = null)
    {
        if (string.IsNullOrEmpty(senha))
        {
            throw new ArgumentException("A senha da WebUI não pode ser vazia para gerar hash PBKDF2.", nameof(senha));
        }

        var saltBytes = salt ?? RandomNumberGenerator.GetBytes(Pbkdf2SaltBytes);
        var chave = Rfc2898DeriveBytes.Pbkdf2(
            Encoding.UTF8.GetBytes(senha),
            saltBytes,
            Pbkdf2Iteracoes,
            HashAlgorithmName.SHA512,
            Pbkdf2KeyBytes);

        return $"{PrefixoQt}{Convert.ToBase64String(saltBytes)}:{Convert.ToBase64String(chave)}{SufixoQt}";
    }

    /// <summary>Verifica se uma senha corresponde ao valor WebUI\Password_PBKDF2 salvo no INI.</summary>
    public static bool ValidarHashPbkdf2(string? senha, string? hashIni)
    {
        if (string.IsNullOrEmpty(senha) || string.IsNullOrWhiteSpace(hashIni))
        {
            return false;
        }

        var bruto = hashIni.Trim().Trim('"', '\'');
        if (!bruto.StartsWith(PrefixoQt, StringComparison.Ordinal) || !bruto.EndsWith(SufixoQt, StringComparison.Ordinal))
        {
            return false;
        }

        var miolo = bruto[PrefixoQt.Length..^SufixoQt.Length];
        var idx = miolo.IndexOf(':');
        if (idx <= 0)
        {
            return false;
        }

        try
        {
            var saltBytes = Convert.FromBase64String(miolo[..idx]);
            var chaveEsperada = Convert.FromBase64String(miolo[(idx + 1)..]);
            if (saltBytes.Length != Pbkdf2SaltBytes || chaveEsperada.Length != Pbkdf2KeyBytes)
            {
                return false;
            }

            var chaveCalculada = Rfc2898DeriveBytes.Pbkdf2(
                Encoding.UTF8.GetBytes(senha),
                saltBytes,
                Pbkdf2Iteracoes,
                HashAlgorithmName.SHA512,
                Pbkdf2KeyBytes);

            return CryptographicOperations.FixedTimeEquals(chaveCalculada, chaveEsperada);
        }
        catch (FormatException)
        {
            return false;
        }
    }
}
