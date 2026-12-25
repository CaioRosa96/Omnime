using Avalonia.Controls;
using Avalonia.Interactivity;

namespace Ace.Desktop.Views;

/// <summary>Barra reutilizável de confirmação inline para ações destrutivas ou sensíveis.</summary>
public sealed partial class ConfirmacaoInlineBar : UserControl
{
    private Func<Task>? _aoConfirmar;

    public ConfirmacaoInlineBar()
    {
        InitializeComponent();
    }

    public void Solicitar(string mensagem, Func<Task> aoConfirmar)
    {
        TxtMensagem.Text = mensagem;
        _aoConfirmar = aoConfirmar;
        IsVisible = true;
    }

    public void Ocultar()
    {
        _aoConfirmar = null;
        IsVisible = false;
    }

    private async void OnConfirmarClick(object? sender, RoutedEventArgs e)
    {
        var acao = _aoConfirmar;
        Ocultar();
        if (acao is not null)
        {
            await acao().ConfigureAwait(true);
        }
    }

    private void OnCancelarClick(object? sender, RoutedEventArgs e) => Ocultar();
}
