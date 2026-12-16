using Ace.Desktop.Infra;
using Ace.Presentation;
using Avalonia;
using Avalonia.Controls;
using Avalonia.Controls.ApplicationLifetimes;
using Avalonia.Markup.Xaml;
using Avalonia.Media.Imaging;
using Avalonia.Platform;
using Avalonia.Threading;

namespace Ace.Desktop;

/// <summary>Ponte de despacho thread-safe conectando o núcleo .NET ao loop principal do Avalonia.</summary>
public sealed class AvaloniaUiDispatcher : IInterfaceGraficaPort
{
    private readonly IClassicDesktopStyleApplicationLifetime? _lifetime;

    public AvaloniaUiDispatcher(IClassicDesktopStyleApplicationLifetime? lifetime)
    {
        _lifetime = lifetime;
    }

    public void Dispatch(Action callback)
    {
        if (Dispatcher.UIThread.CheckAccess())
        {
            callback();
        }
        else
        {
            Dispatcher.UIThread.Post(callback);
        }
    }

    public void Schedule(int delayMs, Action callback)
        => DispatcherTimer.RunOnce(callback, TimeSpan.FromMilliseconds(Math.Max(1, delayMs)));

    public void Run()
    {
        // O loop é gerenciado por StartWithClassicDesktopLifetime.
    }

    public void Close() => _lifetime?.Shutdown();
}

/// <summary>Aplicação Avalonia principal com suporte a bandeja do sistema (System Tray).</summary>
public sealed class App : Application
{
    private IAppControllerPort? _controller;
    private MainWindowViewModel? _viewModel;
    private TrayIcon? _trayIcon;

    public override void Initialize()
    {
        AvaloniaXamlLoader.Load(this);
    }

    public override void OnFrameworkInitializationCompleted()
    {
        if (ApplicationLifetime is IClassicDesktopStyleApplicationLifetime desktop)
        {
            var modoMock = Program.ModoMockAtivo;
            TrayNotificationAdapter? notificador = null;
            if (modoMock)
            {
                _controller = new MockAppController();
            }
            else
            {
                notificador = new TrayNotificationAdapter();
                _controller = new RealAppController(notificador, () => Dispatcher.UIThread.Post(() => desktop.Shutdown()));
            }
            var dispatcher = new AvaloniaUiDispatcher(desktop);
            _viewModel = new MainWindowViewModel(_controller, dispatcher, modoMock);
            ThemeResourceApplier.AplicarNoAplicativo(_viewModel.PaletaAtual);

            var janela = new MainWindow(_viewModel);
            desktop.MainWindow = janela;
            desktop.ShutdownMode = ShutdownMode.OnMainWindowClose;
            desktop.Exit += (_, _) => EncerrarRecursos();

            ConfigurarSystemTray(desktop, janela);
            notificador?.VincularTrayIcon(_trayIcon);
            _ = _viewModel.InicializarAsync();
        }

        base.OnFrameworkInitializationCompleted();
    }

    private void ConfigurarSystemTray(IClassicDesktopStyleApplicationLifetime desktop, Window janela)
    {
        var menu = new NativeMenu();
        var itemAbrir = new NativeMenuItem("Abrir ACE");
        itemAbrir.Click += (_, _) =>
        {
            if (janela.WindowState == WindowState.Minimized)
            {
                janela.WindowState = WindowState.Normal;
            }
            janela.Show();
            janela.Activate();
        };

        var itemCiclo = new NativeMenuItem("Executar Ciclo Agora");
        itemCiclo.Click += (_, _) =>
        {
            if (_viewModel is not null)
            {
                _ = _viewModel.ExecutarCicloAsync();
            }
        };

        var itemSair = new NativeMenuItem("Sair");
        itemSair.Click += (_, _) => desktop.Shutdown();

        menu.Items.Add(itemAbrir);
        menu.Items.Add(itemCiclo);
        menu.Items.Add(new NativeMenuItemSeparator());
        menu.Items.Add(itemSair);

        _trayIcon = new TrayIcon
        {
            ToolTipText = "ACE — Acervo Central de Entretenimento",
            Menu = menu,
            Icon = ThemeResourceApplier.CarregarIconeApp() ?? CriarIconePadrao(),
            IsVisible = true,
        };
        _trayIcon.Clicked += (_, _) =>
        {
            if (janela.WindowState == WindowState.Minimized)
            {
                janela.WindowState = WindowState.Normal;
            }
            janela.Show();
            janela.Activate();
        };
    }

    private static WindowIcon CriarIconePadrao()
    {
        const int lado = 16;
        var bmp = new WriteableBitmap(
            new PixelSize(lado, lado),
            new Vector(96, 96),
            PixelFormat.Bgra8888,
            AlphaFormat.Premul);

        using (var fb = bmp.Lock())
        {
            var pixels = new byte[lado * lado * 4];
            for (var i = 0; i < pixels.Length; i += 4)
            {
                pixels[i] = 0xF6;     // B
                pixels[i + 1] = 0x82; // G
                pixels[i + 2] = 0x3B; // R (#3B82F6 Azul ACE)
                pixels[i + 3] = 0xFF; // A
            }
            global::System.Runtime.InteropServices.Marshal.Copy(pixels, 0, fb.Address, pixels.Length);
        }

        return new WindowIcon(bmp);
    }

    private void EncerrarRecursos()
    {
        _trayIcon?.Dispose();
        _trayIcon = null;
        if (_controller is IDisposable disp)
        {
            disp.Dispose();
        }
    }
}
