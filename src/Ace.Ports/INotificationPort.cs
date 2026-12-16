namespace Ace.Ports;

/// <summary>Contrato para envio de notificações discretas de sistema para a bandeja/desktop.</summary>
public interface INotificationPort
{
    void Notificar(string titulo, string mensagem);
}
