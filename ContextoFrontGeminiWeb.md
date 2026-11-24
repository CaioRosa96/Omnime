You are a Senior Python Desktop UI Architect specializing in CustomTkinter, Pillow (CTkImage), and strict MVC separation.

Your task is to implement the complete, production-ready CustomTkinter Front-End (View layer) for **Omnime**, a standalone Windows desktop Anime Media PVR application, strictly following the attached specification file `especificacao_interface_mvc_customtkinter_omnime.md`.

### STRICT ENGINEERING & CODING RULES (MANDATORY)
1. **Language Rule:** All UI labels, button texts, tooltips, status messages, docstrings, and code comments MUST be written in **Brazilian Portuguese (PT-BR)**.
2. **Zero Emojis Rule:** NEVER use emojis or Unicode pictograms anywhere in comments, docstrings, logs, or UI buttons (use sober text labels like `"Config"`, `"Tema"`, `"Sincronizar"`, `"[OK]"`, `"[ERRO]"`).
3. **Pure View Layer (Strict MVC):**
   - `omnime/interface.py` and all modules inside `omnime/ui/` MUST NOT import `sqlite3`, `requests`, `httpx`, `subprocess`, or any business/network logic.
   - They may only import `customtkinter as ctk`, `from PIL import Image`, Python standard library (`os`, `threading`, `tkinter`), and the DTOs/Protocols from `omnime/contratos_ui.py`.
   - Every user interaction must be delegated to `self._controller` (implementing `ControladorViewPort`).
4. **Mandatory Thread-Safety:**
   - Every public method on `InterfaceGrafica` called by the controller (`render_season_schedule`, `render_watchlist`, `update_episode_card`, `update_cover_image`, `update_system_status`, `log`, `update_progress`) MUST schedule widget mutations on the main thread using `self.after(0, ...)`.
5. **File Size & Modularity:**
   - One cohesive class per file. Keep each file under ~200 lines.
   - Zero placeholders, zero `# TODO`, zero truncated functions, and zero dead/zombie code. Every file must be 100% complete and directly runnable.
6. **Visual Identity & Performance:**
   - Follow the exact Slate/Graphite dark palette (`#111218` window bg, `#1a1b26` sidebar/header/footer bg, `#242636` card bg, `#383a52` card border, `#3b82f6` blue accent, `#10b981` green accent) defined in `omnime/ui/tema.py`.
   - Every UI component must implement `aplicar_tema(self, cores: dict)` so theme switching updates all widgets dynamically.
   - In `grade_semanal.py`, render only the active weekday tab (`Seg`, `Ter`, `Qua`, `Qui`, `Sex`, `Sab`, `Dom`, `Todos`) at a time to keep `CTkScrollableFrame` scrolling fast and smooth.
   - In `card_episodio.py`, display the episode status badge, download progress bar (when downloading), MPC-HC playback progress bar + timestamp label (e.g., `"Parou em 11:42 / 23:40 (49%)"`), primary action button (`"Assistir"`, `"Continuar (11:42)"`, or `"Reassistir"`), and secondary actions (`"Recomecar"`, `"Marcar Assistido"`, `"Pasta"`).

### DELIVERY PLAN (3 BATCHES TO PREVENT TOKEN TRUNCATION)
Because there are 13 files, DO NOT output all files in a single response. Deliver them in **3 complete batches**, providing the full, unabridged Python code for every file in the current batch:

- **BATCH 1 (Foundation & Shell):**
  1. `omnime/contratos_ui.py` (All frozen dataclasses/DTOs and `@runtime_checkable` Protocols `ControladorViewPort` and `InterfaceGraficaPort`)
  2. `omnime/ui/__init__.py`
  3. `omnime/ui/tema.py` (`TEMAS`, `CORES`, `obter_tema_ativo`, `definir_tema`)
  4. `omnime/ui/header.py` (`HeaderView`: logo `OMNIME`, version badge, season selector `CTkOptionMenu`, search filter `CTkEntry`, buttons `Sincronizar`, `Tema`, `Config`)
  5. `omnime/ui/sidebar.py` (`SidebarView`: navigation buttons `Grade Semanal`, `Minha Watchlist`, `Em Andamento`, `Downloads Ativos`, summary counters, and external engine status indicators for `qBittorrent`, `Tradutor26`, `MPC-HC`, and `Scheduler` toggle)
  6. `omnime/ui/footer.py` (`FooterView`: status label, activity percentage, `CTkProgressBar`, `Verificar Agora` button, and collapsible accordion `Console de Logs` drawer with `CTkTextbox`)

- **BATCH 2 (Core Views & Cards):**
  7. `omnime/ui/card_anime.py` (`CardAnimeTemporada`: 110x155 `CTkImage` cover with clean fallback placeholder when `cover_local_path` is `None`, canonical title, studio, local airing time, next episode badge, `Acompanhar` / `Editar Perfil` button)
  8. `omnime/ui/grade_semanal.py` (`PainelGradeSemanalView`: weekday `CTkSegmentedButton` `Seg`..`Dom` + `Todos`, search filtering, responsive multi-column grid inside `CTkScrollableFrame`, and in-place cover update method)
  9. `omnime/ui/card_episodio.py` (`CardEpisodio`: status badge using the theme status colors, MPC-HC playback progress bar and formatted `MM:SS` resume button, download progress bar, and action buttons)
  10. `omnime/ui/watchlist.py` (`PainelWatchlistView`: expandable/grouped list of tracked animes and their `CardEpisodio` items, supporting filter modes for `Todos`, `Em Andamento / Prontos`, and `Downloads Ativos`, plus targeted single-card update `atualizar_card_episodio(episode_dto)`)

- **BATCH 3 (Modals, Main Window & Standalone Prototype Runner):**
  11. `omnime/ui/modal_perfil_anime.py` (`ModalPerfilAnime`: `CTkToplevel` modal to configure `SearchProfileDTO` — preferred fansub groups, resolution, codec, target subtitle language, `.5` recap policy, Whisperfile checkbox, and custom aliases)
  12. `omnime/ui/modal_config.py` (`ModalConfiguracoes`: `CTkToplevel` modal to edit `AppConfigDTO` with folder/file browse buttons `filedialog` for Library dir, `TradutorLegendas26.exe`, `mpc-hc64.exe`, and qBittorrent WebUI credentials)
  13. `omnime/interface.py` (`InterfaceGrafica(ctk.CTk)` implementing `InterfaceGraficaPort`, wiring `HeaderView`, `SidebarView`, `PainelGradeSemanalView`, `PainelWatchlistView`, `FooterView`, modals, theme switching, and `self.after(0, ...)` callbacks)
  14. `prototipo_interface_omnime.py` (Standalone runnable entrypoint bundling `MockControladorApp` so running `python prototipo_interface_omnime.py` opens the full interactive Omnime GUI immediately for visual testing)

Start now by generating **BATCH 1** (files 1 to 6) in full, with zero omissions. Then stop and wait for my confirmation to proceed to Batch 2.