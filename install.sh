#!/bin/bash
# ==============================================================================
# Script de Instalação e Restauração Completa - Arch Linux GNOME Rice & Dev
# ==============================================================================

# Validação: Não executar diretamente como root com sudo
if [ "$EUID" -eq 0 ]; then
    echo "⚠️ Por favor, execute o script como seu usuário normal:"
    echo "   ./install.sh"
    echo "O script solicitará privilégios sudo quando necessário."
    exit 1
fi

CURRENT_USER=$(whoami)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET_HOME="$HOME"

echo "================================================================="
echo " 🚀 Iniciando Instalação do Rice e Ambiente Arch Linux Completo"
echo " 👤 Usuário: $CURRENT_USER | Home: $TARGET_HOME"
echo " 📁 Diretório do Repositório: $SCRIPT_DIR"
echo "================================================================="
echo ""

# Solicitar senha sudo logo no início e manter a sessão ativa em segundo plano
sudo -v
while true; do sudo -n true; sleep 50; kill -0 "$$" || exit; done 2>/dev/null &
SUDO_KEEP_ALIVE_PID=$!
trap 'kill $SUDO_KEEP_ALIVE_PID 2>/dev/null' EXIT

# 0. ASSISTENTE DE CHAVES, IDENTIDADE E APIS PESSOAIS
echo "🔑 Configuração Inicial: Identidade e Chaves de API..."
if [ -f "$SCRIPT_DIR/scripts/setup-keys.sh" ]; then
    bash "$SCRIPT_DIR/scripts/setup-keys.sh" || true
fi
echo ""

# 1. HABILITAR REPOSITÓRIO MULTILIB E CONFIGURAR IDIOMA (pt_BR)
echo "⚙️ 1. Habilitando repositório [multilib] em /etc/pacman.conf..."
if grep -q "^#\[multilib\]" /etc/pacman.conf; then
    sudo sed -i '/^#\[multilib\]/,/^#Include/ s/^#//' /etc/pacman.conf
    echo "  ✓ Multilib ativado."
else
    echo "  ✓ Multilib já estava ativo."
fi

echo "🌐 Configurando idioma do sistema para Português (pt_BR.UTF-8)..."
sudo sed -i 's/^#pt_BR.UTF-8 UTF-8/pt_BR.UTF-8 UTF-8/' /etc/locale.gen
sudo sed -i 's/^#en_US.UTF-8 UTF-8/en_US.UTF-8 UTF-8/' /etc/locale.gen
sudo locale-gen > /dev/null 2>&1 || true
echo "LANG=pt_BR.UTF-8" | sudo tee /etc/locale.conf > /dev/null
export LANG=pt_BR.UTF-8
export LC_ALL=pt_BR.UTF-8
echo "  ✓ Idioma pt_BR.UTF-8 configurado."

# 2. ATUALIZAR CHAVES E BASE DO PACMAN
echo ""
echo "🔑 2. Atualizando chaves do sistema..."
sudo pacman -Sy --noconfirm archlinux-keyring

# Resolver conflito comum do jack2 com pipewire-jack
sudo pacman -Rdd --noconfirm jack2 2>/dev/null || true

# 3. INSTALAÇÃO DO YAY (AUR HELPER)
echo ""
echo "🛠️ 3. Verificando/Instalando Yay..."
if ! command -v yay &> /dev/null; then
    echo "  -> Instalando dependências básicas de compilação..."
    sudo pacman -S --needed --noconfirm base-devel git python-pipx wget unzip
    
    echo "  -> Baixando e instalando yay-bin (AUR)..."
    rm -rf /tmp/yay-bin
    git clone https://aur.archlinux.org/yay-bin.git /tmp/yay-bin
    (cd /tmp/yay-bin && makepkg -s --noconfirm)
    sudo pacman -U --noconfirm /tmp/yay-bin/yay-bin-*.pkg.tar.zst
    rm -rf /tmp/yay-bin
    echo "  ✓ Yay instalado com sucesso!"
else
    echo "  ✓ Yay já está instalado."
fi

# 4. INSTALAÇÃO DE PACOTES CRÍTICOS NATIVOS (Zsh, Ferramentas, Áudio, Imagens)
echo ""
echo "📦 4. Instalando pacotes base e essenciais..."
CRITICAL_PKGS=(
    "zsh" "zsh-autosuggestions" "zsh-syntax-highlighting"
    "git" "github-cli" "base-devel" "curl" "wget"
    "imagemagick" "fastfetch" "alacritty" "wezterm"
    "btop" "cava" "conky" "neofetch"
    "pipewire" "pipewire-alsa" "pipewire-jack" "pipewire-pulse" "wireplumber"
    "python-pywal" "python-gobject" "python-evdev" "libayatana-appindicator"
    "gtksourceview4" "libnotify" "psmisc" "nautilus-python"
    "nodejs" "npm" "electron"
    "dconf" "gnome-shell-extensions" "gnome-tweaks"
    "ttf-jetbrains-mono-nerd" "noto-fonts" "noto-fonts-cjk"
)
sudo pacman -S --needed --noconfirm "${CRITICAL_PKGS[@]}" || true

# 5. INSTALAÇÃO DOS DEMAIS PACOTES NATIVOS (Pacman)
echo ""
echo "📦 5. Instalando pacotes nativos do repositório oficial..."
INSTALLED_PKGS=$(pacman -Qq 2>/dev/null || true)
REPO_PKGS=$(pacman -Slq 2>/dev/null || true)

REQUESTED_NATIVE=()
if [ -f "$SCRIPT_DIR/pkg-lists/pacman_native.txt" ]; then
    while read -r pkg; do
        [[ -z "$pkg" || "$pkg" =~ ^# ]] && continue
        REQUESTED_NATIVE+=("$pkg")
    done < "$SCRIPT_DIR/pkg-lists/pacman_native.txt"
fi

# Detecção inteligente de GPU (NVIDIA vs Intel/AMD)
HAS_NVIDIA=false
if command -v lspci &>/dev/null && lspci | grep -qi "nvidia"; then
    HAS_NVIDIA=true
    echo "🎮 GPU NVIDIA detectada (ex: RTX 3060)! Mantendo e instalando drivers NVIDIA..."
else
    echo "ℹ️ Nenhuma GPU NVIDIA detectada nesta máquina. Drivers da NVIDIA serão ignorados para evitar incompatibilidades."
fi

TO_INSTALL_PACMAN=()
for pkg in "${REQUESTED_NATIVE[@]}"; do
    if [ "$HAS_NVIDIA" = false ] && echo "$pkg" | grep -qE '^(nvidia|cuda|cudnn|libva-nvidia|lib32-nvidia|opencl-nvidia|python-pytorch-cuda)'; then
        continue
    fi
    if ! echo "$INSTALLED_PKGS" | grep -qx "$pkg" && echo "$REPO_PKGS" | grep -qx "$pkg"; then
        TO_INSTALL_PACMAN+=("$pkg")
    fi
done

if [ ${#TO_INSTALL_PACMAN[@]} -gt 0 ]; then
    echo "  -> Instalando ${#TO_INSTALL_PACMAN[@]} pacotes nativos..."
    if ! sudo pacman -S --needed --noconfirm "${TO_INSTALL_PACMAN[@]}"; then
        echo "  ⚠️ Instalando pacotes individualmente para contornar eventuais conflitos..."
        for pkg in "${TO_INSTALL_PACMAN[@]}"; do
            sudo pacman -S --needed --noconfirm "$pkg" 2>/dev/null || echo "  ⚠️ Não foi possível instalar: $pkg"
        done
    fi
else
    echo "  ✓ Todos os pacotes nativos solicitados já estão instalados!"
fi

# 6. INSTALAÇÃO DE PACOTES AUR (Yay)
echo ""
echo "🚀 6. Instalando pacotes do AUR via Yay..."
REQUESTED_AUR=()
if [ -f "$SCRIPT_DIR/pkg-lists/aur_packages.txt" ]; then
    while read -r pkg; do
        [[ -z "$pkg" || "$pkg" =~ ^# || "$pkg" =~ -debug$ ]] && continue
        REQUESTED_AUR+=("$pkg")
    done < "$SCRIPT_DIR/pkg-lists/aur_packages.txt"
fi

TO_INSTALL_AUR=()
INSTALLED_PKGS=$(pacman -Qq 2>/dev/null || true)
for pkg in "${REQUESTED_AUR[@]}"; do
    if [ "$HAS_NVIDIA" = false ] && echo "$pkg" | grep -qE '^(nvidia|cuda|cudnn)'; then
        continue
    fi
    if ! echo "$INSTALLED_PKGS" | grep -qx "$pkg" && ! echo "$REPO_PKGS" | grep -qx "$pkg"; then
        TO_INSTALL_AUR+=("$pkg")
    fi
done

if [ ${#TO_INSTALL_AUR[@]} -gt 0 ]; then
    echo "  -> Instalando ${#TO_INSTALL_AUR[@]} pacotes do AUR..."
    for pkg in "${TO_INSTALL_AUR[@]}"; do
        echo "     -> AUR: $pkg"
        yay -S --needed --noconfirm --answerclean None --answerdiff None "$pkg" || echo "⚠️ Aviso: Pacote AUR $pkg não pôde ser instalado."
    done
else
    echo "  ✓ Todos os pacotes AUR necessários já estão instalados!"
fi

# 7. INSTALAÇÃO DE FLATPAKS
echo ""
echo "📦 7. Verificando Flatpaks..."
if command -v flatpak &> /dev/null && [ -f "$SCRIPT_DIR/pkg-lists/flatpak_list.txt" ]; then
    flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo 2>/dev/null || true
    while read -r fp; do
        [[ -z "$fp" || "$fp" =~ ^# ]] && continue
        flatpak install -y flathub "$fp" 2>/dev/null || true
    done < "$SCRIPT_DIR/pkg-lists/flatpak_list.txt"
    echo "  ✓ Flatpaks processados."
fi

# 8. RESTAURAÇÃO DE ARQUIVOS DE PERFIL, SHELL E DOTFILES
echo ""
echo "🐚 8. Restaurando arquivos de ambiente Shell e Perfil..."
for file in .zshrc .p10k.zsh .bashrc .bash_profile .profile .imwheelrc .gitconfig .nvidia-settings-rc; do
    if [ -f "$SCRIPT_DIR/$file" ]; then
        cp -f "$SCRIPT_DIR/$file" "$TARGET_HOME/"
        echo "  ✓ $file"
    fi
done

# 9. RESTAURAÇÃO DE CONFIGURAÇÕES (~/.config) COM BACKUP DE SEGURANÇA
echo ""
echo "⚙️ 9. Restaurando configurações em ~/.config (com backup preventivo)..."
BACKUP_DIR="$TARGET_HOME/.dotfiles-backup-$(date +%Y%m%d_%H%M%S)"
mkdir -p "$TARGET_HOME/.config"

for item in "$SCRIPT_DIR/.config"/*; do
    [ -e "$item" ] || continue
    base="$(basename "$item")"
    # Preservar monitors.xml específico de cada máquina/monitor
    [[ "$base" == "monitors.xml" ]] && continue
    if [ -e "$TARGET_HOME/.config/$base" ]; then
        mkdir -p "$BACKUP_DIR"
        cp -rf "$TARGET_HOME/.config/$base" "$BACKUP_DIR/" 2>/dev/null || true
    fi
    if [ "$base" = "systemd" ]; then
        mkdir -p "$TARGET_HOME/.config/systemd/user"
        cp -f "$item/user/"*.service "$item/user/"*.timer "$TARGET_HOME/.config/systemd/user/" 2>/dev/null || true
    else
        cp -rf "$item" "$TARGET_HOME/.config/" 2>/dev/null || true
    fi
done
rm -f "$TARGET_HOME/.config/tiling-assistant/tiledSessionRestore2.json" 2>/dev/null || true
rm -rf "$TARGET_HOME/.config/'*'" 2>/dev/null || true

# Criar pastas padrão em Português
mkdir -p "$TARGET_HOME/Área de trabalho" "$TARGET_HOME/Documentos" "$TARGET_HOME/Downloads" \
         "$TARGET_HOME/Imagens" "$TARGET_HOME/Músicas" "$TARGET_HOME/Vídeos" \
         "$TARGET_HOME/Modelos" "$TARGET_HOME/Público"

# Migrar conteúdo de pastas antigas em inglês se houver
[ -d "$TARGET_HOME/Desktop" ] && [ -n "$(ls -A "$TARGET_HOME/Desktop" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Desktop/"* "$TARGET_HOME/Área de trabalho/" 2>/dev/null; rmdir "$TARGET_HOME/Desktop" 2>/dev/null || true
[ -d "$TARGET_HOME/Documents" ] && [ -n "$(ls -A "$TARGET_HOME/Documents" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Documents/"* "$TARGET_HOME/Documentos/" 2>/dev/null; rmdir "$TARGET_HOME/Documents" 2>/dev/null || true
[ -d "$TARGET_HOME/Music" ] && [ -n "$(ls -A "$TARGET_HOME/Music" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Music/"* "$TARGET_HOME/Músicas/" 2>/dev/null; rmdir "$TARGET_HOME/Music" 2>/dev/null || true
[ -d "$TARGET_HOME/Videos" ] && [ -n "$(ls -A "$TARGET_HOME/Videos" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Videos/"* "$TARGET_HOME/Vídeos/" 2>/dev/null; rmdir "$TARGET_HOME/Videos" 2>/dev/null || true
[ -d "$TARGET_HOME/Templates" ] && [ -n "$(ls -A "$TARGET_HOME/Templates" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Templates/"* "$TARGET_HOME/Modelos/" 2>/dev/null; rmdir "$TARGET_HOME/Templates" 2>/dev/null || true
[ -d "$TARGET_HOME/Public" ] && [ -n "$(ls -A "$TARGET_HOME/Public" 2>/dev/null)" ] && mv -n "$TARGET_HOME/Public/"* "$TARGET_HOME/Público/" 2>/dev/null; rmdir "$TARGET_HOME/Public" 2>/dev/null || true

# Atualizar mapeamento de diretórios do XDG
if command -v xdg-user-dirs-update &> /dev/null; then
    xdg-user-dirs-update --force 2>/dev/null || true
fi
if command -v xdg-user-dirs-gtk-update &> /dev/null; then
    xdg-user-dirs-gtk-update 2>/dev/null || true
fi
echo "  ✓ Pastas e configurações restauradas em Português."

# 10. RESTAURAÇÃO DE ASSETS (Temas, Fontes, Ícones, Extensões e Wallpapers)
echo ""
echo "🎨 10. Restaurando assets visuais, fontes, ícones e extensões..."
[ -d "$SCRIPT_DIR/.rion-dotfiles" ] && cp -rf "$SCRIPT_DIR/.rion-dotfiles" "$TARGET_HOME/"
[ -d "$SCRIPT_DIR/grub2-themes" ] && cp -rf "$SCRIPT_DIR/grub2-themes" "$TARGET_HOME/"

mkdir -p "$TARGET_HOME/Pictures/Wallpaper" "$TARGET_HOME/.local/bin" "$TARGET_HOME/.local/share"
if [ -d "$SCRIPT_DIR/Pictures" ]; then
    cp -rf "$SCRIPT_DIR/Pictures/"* "$TARGET_HOME/Pictures/" 2>/dev/null || true
fi

if [ -d "$SCRIPT_DIR/.local/bin" ]; then
    cp -rf --remove-destination "$SCRIPT_DIR/.local/bin/"* "$TARGET_HOME/.local/bin/" 2>/dev/null || true
    chmod +x "$TARGET_HOME/.local/bin/"* 2>/dev/null || true
fi

if [ -d "$SCRIPT_DIR/scripts" ]; then
    mkdir -p "$TARGET_HOME/scripts"
    cp -rf "$SCRIPT_DIR/scripts/"*.sh "$TARGET_HOME/scripts/" 2>/dev/null || true
    chmod +x "$TARGET_HOME/scripts/"*.sh 2>/dev/null || true
fi

if [ -d "$SCRIPT_DIR/.local/share" ]; then
    cp -rf --remove-destination "$SCRIPT_DIR/.local/share/"* "$TARGET_HOME/.local/share/" 2>/dev/null || true
fi

# Compilar schemas das extensões GNOME
for schema_dir in "$TARGET_HOME"/.local/share/gnome-shell/extensions/*/schemas; do
    if [ -d "$schema_dir" ]; then
        glib-compile-schemas "$schema_dir" 2>/dev/null || true
    fi
done
echo "  ✓ Schemas de extensões compilados."

# Atualizar cache de fontes
if command -v fc-cache &> /dev/null; then
    echo "  -> Atualizando cache de fontes..."
    fc-cache -f "$TARGET_HOME/.local/share/fonts" 2>/dev/null || true
    echo "  ✓ Fontes Nerd Fonts registradas."
fi

# 11. OH-MY-ZSH E POWERLEVEL10K
echo ""
echo "⚡ 11. Configurando Oh-My-Zsh..."
if [ ! -d "$TARGET_HOME/.oh-my-zsh" ]; then
    sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)" "" --unattended 2>/dev/null || true
fi
mkdir -p "$TARGET_HOME/.oh-my-zsh/custom"
[ -d "$SCRIPT_DIR/.oh-my-zsh/custom" ] && cp -rf "$SCRIPT_DIR/.oh-my-zsh/custom/"* "$TARGET_HOME/.oh-my-zsh/custom/" 2>/dev/null || true
echo "  ✓ Customizações do Zsh restauradas."

# 11.1 CONFIGURAÇÕES DO ANTIGRAVITY (AGY)
if [ -d "$SCRIPT_DIR/.gemini" ]; then
    echo "🤖 11.1 Restaurando configurações, skills e plugins do Antigravity (agy)..."
    mkdir -p "$TARGET_HOME/.gemini/antigravity-cli"
    [ -f "$SCRIPT_DIR/.gemini/GEMINI.md" ] && cp -f "$SCRIPT_DIR/.gemini/GEMINI.md" "$TARGET_HOME/.gemini/"
    [ -f "$SCRIPT_DIR/.gemini/antigravity-cli/settings.json" ] && cp -f "$SCRIPT_DIR/.gemini/antigravity-cli/settings.json" "$TARGET_HOME/.gemini/antigravity-cli/"
    if [ -d "$SCRIPT_DIR/.gemini/config" ]; then
        mkdir -p "$TARGET_HOME/.gemini/config"
        rsync -a --delete "$SCRIPT_DIR/.gemini/config/" "$TARGET_HOME/.gemini/config/"
    fi
    echo "  ✓ Configurações do Antigravity (agy) restauradas."
fi

# 12. CONFIGURAÇÕES E EXTENSÕES DO VS CODE
echo ""
echo "💻 12. Restaurando configurações do VS Code..."
mkdir -p "$TARGET_HOME/.config/Code/User"
if [ -d "$SCRIPT_DIR/.config/Code/User" ]; then
    cp -rf "$SCRIPT_DIR/.config/Code/User/"* "$TARGET_HOME/.config/Code/User/" 2>/dev/null || true
fi

CODE_BIN=$(command -v code || command -v visual-studio-code || true)
if [ -n "$CODE_BIN" ] && [ -f "$SCRIPT_DIR/pkg-lists/vscode_extensions.txt" ]; then
    echo "  -> Instalando extensões do VS Code..."
    while read -r ext; do
        [[ -z "$ext" || "$ext" =~ ^# ]] && continue
        "$CODE_BIN" --install-extension "$ext" --force 2>/dev/null || true
    done < "$SCRIPT_DIR/pkg-lists/vscode_extensions.txt"
    echo "  ✓ Extensões do VS Code instaladas."
fi

# 13. DCONF & CONFIGURAÇÕES DO GNOME (filtrando tamanhos/monitores fixos para respeitar o monitor atual)
echo ""
echo "🎛️ 13. Restaurando banco de configurações do GNOME (dconf)..."
DCONF_MONITOR_FILTER='^(window-size|window-width|window-height|last-window-size|initial-size|initial-size-file-chooser|window-state|preferred-monitor|monitor-count)='
if [ -f "$SCRIPT_DIR/gnome-settings/full-backup.dconf" ]; then
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/full-backup.dconf" | grep -vE "$DCONF_MONITOR_FILTER" | dconf load / 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/gnome-shell-backup.dconf" ]; then
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/gnome-shell-backup.dconf" | grep -vE "$DCONF_MONITOR_FILTER" | dconf load /org/gnome/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/github-extensions.dconf" ]; then
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/github-extensions.dconf" | grep -vE '^(width|height)=' | dconf load /com/github/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/gnome-extensions.dconf" ]; then
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/gnome-extensions.dconf" | grep -vE "$DCONF_MONITOR_FILTER" | dconf load /org/gnome/shell/extensions/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/nautilus.dconf" ]; then
    grep -vE "$DCONF_MONITOR_FILTER" "$SCRIPT_DIR/gnome-settings/nautilus.dconf" | dconf load /org/gnome/nautilus/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/tracker.dconf" ]; then
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/tracker.dconf" | dconf load /org/freedesktop/tracker/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/gtk-file-chooser.dconf" ]; then
    grep -vE "$DCONF_MONITOR_FILTER" "$SCRIPT_DIR/gnome-settings/gtk-file-chooser.dconf" | dconf load /org/gtk/settings/file-chooser/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/media-keys.dconf" ]; then
    dconf reset -f /org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/custom5/ 2>/dev/null || true
    sed "s|/home/vinicius|$TARGET_HOME|g" "$SCRIPT_DIR/gnome-settings/media-keys.dconf" | dconf load /org/gnome/settings-daemon/plugins/media-keys/ 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/wm-keybindings.dconf" ]; then
    dconf load /org/gnome/desktop/wm/keybindings/ < "$SCRIPT_DIR/gnome-settings/wm-keybindings.dconf" 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/wm-preferences.dconf" ]; then
    dconf load /org/gnome/desktop/wm/preferences/ < "$SCRIPT_DIR/gnome-settings/wm-preferences.dconf" 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/gnome-interface.dconf" ]; then
    dconf load /org/gnome/desktop/interface/ < "$SCRIPT_DIR/gnome-settings/gnome-interface.dconf" 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/console.dconf" ]; then
    grep -vE "$DCONF_MONITOR_FILTER" "$SCRIPT_DIR/gnome-settings/console.dconf" | dconf load /org/gnome/Console/ 2>/dev/null || true
fi

# Ajustar eventuais caminhos com usuário hardcoded nas configs e atalhos restaurados
find "$TARGET_HOME/.config" "$TARGET_HOME/.local/share/applications" -maxdepth 3 -type f \( -name "*.json" -o -name "*.conf" -o -name "*.ini" -o -name "*.sh" -o -name "*.desktop" -o -name "*.service" \) -exec sed -i "s|/home/vinicius|$TARGET_HOME|g" {} + 2>/dev/null || true

# Atualizar caches de ícones e .desktop antes de aplicar a grade de aplicativos
if command -v gtk-update-icon-cache &>/dev/null && [ -d "$TARGET_HOME/.local/share/icons/hicolor" ]; then
    gtk-update-icon-cache -f -t "$TARGET_HOME/.local/share/icons/hicolor" 2>/dev/null || true
fi
if command -v update-desktop-database &>/dev/null && [ -d "$TARGET_HOME/.local/share/applications" ]; then
    update-desktop-database "$TARGET_HOME/.local/share/applications" 2>/dev/null || true
fi

if [ -f "$SCRIPT_DIR/gnome-settings/app-folders.dconf" ]; then
    dconf load /org/gnome/desktop/app-folders/ < "$SCRIPT_DIR/gnome-settings/app-folders.dconf" 2>/dev/null || true
fi
if [ -f "$SCRIPT_DIR/gnome-settings/app-picker-layout.gv" ]; then
    dconf write /org/gnome/shell/app-picker-layout "$(cat "$SCRIPT_DIR/gnome-settings/app-picker-layout.gv")" 2>/dev/null || true
fi


# Habilitar extensões do GNOME
if [ -f "$SCRIPT_DIR/pkg-lists/gnome_extensions_enabled.txt" ] && command -v gnome-extensions &> /dev/null; then
    echo "  -> Habilitando extensões ativas..."
    gnome-extensions disable tiling-assistant@leleat-on-github 2>/dev/null || true
    gnome-extensions disable display-brightness-ddcutil@themightydeity.github.com 2>/dev/null || true
    while read -r ext; do
        [[ -z "$ext" || "$ext" =~ ^# ]] && continue
        gnome-extensions enable "$ext" 2>/dev/null || true
    done < "$SCRIPT_DIR/pkg-lists/gnome_extensions_enabled.txt"
    echo "  ✓ Extensões do GNOME ativadas."
fi

# 14. APLICAR WALLPAPER E WPGTK / PYWAL
echo ""
echo "🖼️ 14. Aplicando Wallpaper e Esquema de Cores Pywal..."
if [ -f "$SCRIPT_DIR/wallpaper_atual.jpg" ]; then
    cp -f "$SCRIPT_DIR/wallpaper_atual.jpg" "$TARGET_HOME/Pictures/wallpaper_atual.jpg" 2>/dev/null || true
    gsettings set org.gnome.desktop.background picture-uri "file://$TARGET_HOME/Pictures/wallpaper_atual.jpg" 2>/dev/null || true
    gsettings set org.gnome.desktop.background picture-uri-dark "file://$TARGET_HOME/Pictures/wallpaper_atual.jpg" 2>/dev/null || true
fi

if command -v wpg &> /dev/null; then
    WALL_TO_APPLY="$TARGET_HOME/Pictures/wallpaper_atual.jpg"
    [ ! -f "$WALL_TO_APPLY" ] && WALL_TO_APPLY=$(find "$TARGET_HOME/Pictures/Wallpaper" -type f 2>/dev/null | head -n 1)
    if [ -n "$WALL_TO_APPLY" ] && [ -f "$WALL_TO_APPLY" ]; then
        wpg -a "$WALL_TO_APPLY" 2>/dev/null || true
        wpg -s "$WALL_TO_APPLY" 2>/dev/null || true
    fi
fi


# 14.1 RESTAURAR SYSTEM TRAY E OTIMIZAÇÕES DO KERNEL
echo ""
echo "🖥️ 14.1 Restaurando System Tray e Painel de Controle de Serviços..."
if [ -d "$SCRIPT_DIR/system-tray" ]; then
    mkdir -p "$TARGET_HOME/system-tray"
    cp -rf "$SCRIPT_DIR/system-tray/"* "$TARGET_HOME/system-tray/" 2>/dev/null || true
    if [ -f "$TARGET_HOME/system-tray/install-desktop.sh" ]; then
        chmod +x "$TARGET_HOME/system-tray/install-desktop.sh"
        bash "$TARGET_HOME/system-tray/install-desktop.sh" 2>/dev/null || true
    fi
    sudo tee /etc/polkit-1/rules.d/50-system-tray.rules > /dev/null << 'RULE' 2>/dev/null || true
polkit.addRule(function(action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" && subject.isInGroup("wheel")) {
        return polkit.Result.YES;
    }
});
RULE
    echo "  ✓ System Tray instalado e atalhos registrados."
fi

if [ -d "$SCRIPT_DIR/openwhip-visual" ]; then
    mkdir -p "$TARGET_HOME/openwhip-visual"
    cp -rf "$SCRIPT_DIR/openwhip-visual/"* "$TARGET_HOME/openwhip-visual/" 2>/dev/null || true
    if [ ! -x "$TARGET_HOME/openwhip-visual/node_modules/electron/dist/electron" ] && command -v npm &>/dev/null; then
        echo "  -> Instalando binário Electron do OpenWhip Visual (Chicote)..."
        (
            cd "$TARGET_HOME/openwhip-visual" && \
            npm install --no-audit --no-fund && \
            node -e 'const {downloadArtifact}=require("./node_modules/@electron/get"); const {version}=require("./node_modules/electron/package.json"); downloadArtifact({version,artifactName:"electron",platform:"linux",arch:"x64"}).then(z=>{require("fs").mkdirSync("node_modules/electron/dist",{recursive:true}); require("child_process").execFileSync("unzip",["-o","-q",z,"-d","node_modules/electron/dist"]); require("fs").writeFileSync("node_modules/electron/path.txt","electron");});'
        ) || true
    fi
    if ! pgrep -f "$TARGET_HOME/openwhip-visual" >/dev/null 2>&1; then
        if [ -x "$TARGET_HOME/openwhip-visual/node_modules/electron/dist/electron" ]; then
            nohup "$TARGET_HOME/openwhip-visual/node_modules/electron/dist/electron" "$TARGET_HOME/openwhip-visual" >/dev/null 2>&1 &
        elif command -v electron >/dev/null 2>&1; then
            nohup electron "$TARGET_HOME/openwhip-visual" >/dev/null 2>&1 &
        fi
    fi
    echo "  ✓ OpenWhip Visual restaurado."
fi

if [ -d "$SCRIPT_DIR/rea-studio" ]; then
    echo "🔍 14.3 Restaurando REA Studio..."
    mkdir -p "$TARGET_HOME/rea-studio"
    cp -rf "$SCRIPT_DIR/rea-studio/"* "$TARGET_HOME/rea-studio/" 2>/dev/null || true
    if [ ! -d "$TARGET_HOME/rea-studio/node_modules" ] && command -v npm &>/dev/null; then
        echo "  -> Instalando dependências Node do REA Studio..."
        (cd "$TARGET_HOME/rea-studio" && npm install --no-audit --no-fund) || true
    fi
    echo "  ✓ REA Studio restaurado."
fi

if [ -f "$SCRIPT_DIR/etc/sysctl.d/99-desktop-responsiveness.conf" ]; then
    echo "⚡ Restaurando configurações de responsividade para Downloads e Jogos (/etc/sysctl.d)..."
    sudo mkdir -p /etc/sysctl.d
    sudo cp -f "$SCRIPT_DIR/etc/sysctl.d/99-desktop-responsiveness.conf" /etc/sysctl.d/
    sudo sysctl --system >/dev/null 2>&1 || true
    echo "  ✓ Parâmetros de I/O e Google BBR aplicados."
fi


# 14.2 OTIMIZAÇÕES DO GERENCIADOR DE ARQUIVOS (NAUTILUS & RCLONE)
echo ""
echo "📁 14.2 Configurando Gerenciador de Arquivos e Pastas em Nuvem..."
mkdir -p "$TARGET_HOME/GoogleDrive" "$TARGET_HOME/DriveUnimar"
rm -f "$TARGET_HOME/GoogleDrive/.trackerignore" "$TARGET_HOME/GoogleDrive/.nomedia" 2>/dev/null || true
rm -f "$TARGET_HOME/DriveUnimar/.trackerignore" "$TARGET_HOME/DriveUnimar/.nomedia" 2>/dev/null || true

# Configurar indexador do GNOME para ignorar pastas de nuvem
gsettings set org.freedesktop.Tracker3.Miner.Files ignored-directories "['po', 'CVS', 'core-dumps', 'lost+found', 'DriveUnimar', 'GoogleDrive']" 2>/dev/null || true
gsettings set org.gnome.nautilus.preferences show-image-thumbnails "local-only" 2>/dev/null || true

# Habilitar montagem em nuvem apenas se os remotes rclone estiverem configurados
find "$TARGET_HOME/.config/systemd/user" -maxdepth 2 -path '*.wants/*' -type f -delete 2>/dev/null || true
rm -f "$TARGET_HOME/.config/systemd/user/default.target.wants/rclone-googledrive.service" "$TARGET_HOME/.config/systemd/user/default.target.wants/rclone-driveunimar.service" 2>/dev/null || true
systemctl --user daemon-reload 2>/dev/null || true
if rclone listremotes 2>/dev/null | grep -q "^GoogleDrive:"; then
    systemctl --user enable --now rclone-googledrive.service 2>/dev/null || true
fi
if rclone listremotes 2>/dev/null | grep -q "^DriveUnimar:"; then
    systemctl --user enable --now rclone-driveunimar.service 2>/dev/null || true
fi
echo "  ✓ Nautilus e Rclone configurados contra travamentos."

# 15. SERVIÇOS DO SISTEMA E SHELL PADRÃO
echo ""
echo "🛠️ 15. Habilitando serviços do sistema..."
sudo systemctl enable --now docker.service 2>/dev/null || true
sudo usermod -aG docker "$CURRENT_USER" 2>/dev/null || true
sudo systemctl enable --now bluetooth.service 2>/dev/null || true
sudo systemctl enable --now NetworkManager.service 2>/dev/null || true

if [ ! -d "/var/lib/mysql" ] && command -v mariadb-install-db &> /dev/null; then
    sudo mariadb-install-db --user=mysql --basedir=/usr --datadir=/var/lib/mysql 2>/dev/null || true
fi
sudo systemctl enable --now mariadb.service 2>/dev/null || true
sudo systemctl enable --now postgresql.service 2>/dev/null || true

# Habilitar serviços de usuário (conky, syncthing, limpeza periódica de extensões, replay, etc.)
mkdir -p "$TARGET_HOME/temp" "$TARGET_HOME/Vídeos/Replays"
[ -f "$SCRIPT_DIR/.config/syncthing/stignore.default" ] && cp -f "$SCRIPT_DIR/.config/syncthing/stignore.default" "$TARGET_HOME/temp/.stignore" 2>/dev/null || true
find "$TARGET_HOME/.config/systemd/user" -maxdepth 2 -path '*.wants/*' -type f -delete 2>/dev/null || true
rm -f "$TARGET_HOME/.config/systemd/user/graphical-session.target.wants/gpu-screen-recorder-replay.service" 2>/dev/null || true
systemctl --user daemon-reload 2>/dev/null || true
systemctl --user enable --now syncthing.service leis-sync.timer backup-dotfiles.timer clean-user-cache.timer clean-old-extensions.timer conky.service 2>/dev/null || true
systemctl --user enable gamemoded.service 2>/dev/null || true
if command -v gpu-screen-recorder >/dev/null 2>&1 && [ -f "$TARGET_HOME/.config/systemd/user/gpu-screen-recorder-replay.service" ]; then
    systemctl --user enable --now gpu-screen-recorder-replay.service 2>/dev/null || true
fi

# 16. CORREÇÕES DO GNOME 51 E MANUTENÇÃO
echo ""
echo "🔧 16. Aplicando correções do GNOME 51 e rotinas de manutenção..."
if [ -f "$SCRIPT_DIR/scripts/fix-gnome-51.sh" ]; then
    bash "$SCRIPT_DIR/scripts/fix-gnome-51.sh" || true
fi
if [ -f "$SCRIPT_DIR/scripts/clean-old-extensions.sh" ]; then
    bash "$SCRIPT_DIR/scripts/clean-old-extensions.sh" || true
fi

if [ "$SHELL" != "/bin/zsh" ] && command -v zsh &> /dev/null; then
    echo "  -> Definindo Zsh como shell padrão..."
    sudo chsh -s /bin/zsh "$CURRENT_USER" 2>/dev/null || chsh -s /bin/zsh 2>/dev/null || true
fi

echo ""
echo "================================================================="
echo " ✨ INSTALAÇÃO E RESTAURAÇÃO CONCLUÍDAS COM SUCESSO! ✨"
echo " 🔄 Recomendado reiniciar o computador para aplicar todas as"
echo "    alterações visuais, extensões e serviços do GNOME."
echo "================================================================="
