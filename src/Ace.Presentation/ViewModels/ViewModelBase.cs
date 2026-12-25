using System.ComponentModel;
using System.Runtime.CompilerServices;

namespace Ace.Presentation.ViewModels;

/// <summary>Base enxuta com notificação de propriedades para ViewModels Zero-GUI.</summary>
public abstract class ViewModelBase : INotifyPropertyChanged
{
    public event PropertyChangedEventHandler? PropertyChanged;

    protected bool SetField<T>(ref T campo, T valor, [CallerMemberName] string? prop = null)
    {
        if (EqualityComparer<T>.Default.Equals(campo, valor))
        {
            return false;
        }
        campo = valor;
        RaisePropertyChanged(prop);
        return true;
    }

    protected void RaisePropertyChanged([CallerMemberName] string? prop = null)
        => PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(prop));
}
