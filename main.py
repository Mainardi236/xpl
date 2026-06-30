import ctypes
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime


RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
REVERSE = "\033[7m"
CYAN = "\033[36m"
GREEN = "\033[32m"
YELLOW = "\033[33m"
RED = "\033[31m"


@dataclass
class Entry:
    name: str
    path: str
    kind: str
    size: str
    modified: str


def formatar_tamanho(bytes_num):
    """Converte bytes para um formato legivel."""
    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if bytes_num < 1024.0:
            return f"{bytes_num:3.1f} {unit}"
        bytes_num /= 1024.0
    return f"{bytes_num:3.1f} EB"


def habilitar_ansi_no_windows():
    if platform.system() != "Windows":
        return

    kernel32 = ctypes.windll.kernel32
    handle = kernel32.GetStdHandle(-11)
    mode = ctypes.c_uint()
    if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
        kernel32.SetConsoleMode(handle, mode.value | 0x0004)


def listar_discos():
    """Lista discos montados no Windows; em Unix, mostra a raiz."""
    discos = []

    if platform.system() == "Windows":
        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        for i in range(26):
            if not bitmask & (1 << i):
                continue

            caminho = f"{chr(65 + i)}:\\"
            try:
                total, _usado, livre = shutil.disk_usage(caminho)
            except OSError:
                continue

            discos.append(
                Entry(
                    name=caminho,
                    path=caminho,
                    kind="Drive",
                    size=formatar_tamanho(total),
                    modified=f"Livre: {formatar_tamanho(livre)}",
                )
            )
    else:
        total, _usado, livre = shutil.disk_usage("/")
        discos.append(
            Entry(
                name="/",
                path="/",
                kind="Raiz",
                size=formatar_tamanho(total),
                modified=f"Livre: {formatar_tamanho(livre)}",
            )
        )

    return discos


def listar_conteudo(caminho):
    """Retorna entradas de uma pasta, com pastas primeiro."""
    entradas = []

    for entrada in os.scandir(caminho):
        try:
            is_dir = entrada.is_dir(follow_symlinks=False)
            is_file = entrada.is_file(follow_symlinks=False)
            stats = entrada.stat(follow_symlinks=False)
        except OSError:
            continue

        if not is_dir and not is_file:
            continue

        entradas.append(
            Entry(
                name=entrada.name,
                path=entrada.path,
                kind="Pasta" if is_dir else "Arquivo",
                size="<DIR>" if is_dir else formatar_tamanho(stats.st_size),
                modified=datetime.fromtimestamp(stats.st_mtime).strftime("%Y-%m-%d %H:%M"),
            )
        )

    return sorted(entradas, key=lambda item: (item.kind != "Pasta", item.name.lower()))


def abrir_arquivo(caminho):
    """Abre um arquivo com o aplicativo padrao do sistema."""
    if platform.system() == "Windows":
        os.startfile(caminho)
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", caminho])
    else:
        subprocess.Popen(["xdg-open", caminho])


def abrir_no_explorer(caminho):
    """Abre uma pasta no gerenciador grafico do sistema."""
    if platform.system() == "Windows":
        subprocess.Popen(["explorer", caminho])
    elif platform.system() == "Darwin":
        subprocess.Popen(["open", caminho])
    else:
        subprocess.Popen(["xdg-open", caminho])


def resolver_caminho(base, destino):
    if not destino:
        return base
    if os.path.isabs(destino):
        return os.path.abspath(destino)
    return os.path.abspath(os.path.join(base, destino))


def buscar_recursivo(caminho, termo, limite=300):
    termo = termo.lower()
    resultados = []

    for raiz, pastas, arquivos in os.walk(caminho):
        nomes = [(nome, True) for nome in pastas] + [(nome, False) for nome in arquivos]
        for nome, is_dir in nomes:
            if termo not in nome.lower():
                continue

            completo = os.path.join(raiz, nome)
            try:
                stats = os.stat(completo)
            except OSError:
                continue

            resultados.append(
                Entry(
                    name=completo,
                    path=completo,
                    kind="Pasta" if is_dir else "Arquivo",
                    size="<DIR>" if is_dir else formatar_tamanho(stats.st_size),
                    modified=datetime.fromtimestamp(stats.st_mtime).strftime("%Y-%m-%d %H:%M"),
                )
            )

            if len(resultados) >= limite:
                return resultados

    return resultados


def limpar_terminal():
    sys.stdout.write("\033[2J\033[H")


def mover_cursor(linha=1, coluna=1):
    sys.stdout.write(f"\033[{linha};{coluna}H")


def esconder_cursor():
    sys.stdout.write("\033[?25l")


def mostrar_cursor():
    sys.stdout.write("\033[?25h")


def cortar(texto, largura):
    if largura <= 0:
        return ""
    if len(texto) <= largura:
        return texto.ljust(largura)
    if largura <= 3:
        return "." * largura
    return texto[: largura - 3] + "..."


def linha_cheia(texto, largura, estilo=""):
    texto = cortar(texto, largura)
    return f"{estilo}{texto}{RESET if estilo else ''}"


class Teclado:
    def __enter__(self):
        if platform.system() == "Windows":
            import msvcrt

            self.msvcrt = msvcrt
            return self

        import termios
        import tty

        self.termios = termios
        self.fd = sys.stdin.fileno()
        self.old_settings = termios.tcgetattr(self.fd)
        tty.setcbreak(self.fd)
        return self

    def __exit__(self, exc_type, exc, tb):
        if platform.system() != "Windows":
            self.termios.tcsetattr(self.fd, self.termios.TCSADRAIN, self.old_settings)

    def ler(self):
        if platform.system() == "Windows":
            tecla = self.msvcrt.getwch()
            if tecla in ("\x00", "\xe0"):
                especiais = {
                    "H": "up",
                    "P": "down",
                    "K": "left",
                    "M": "right",
                    "G": "home",
                    "O": "end",
                    "I": "pageup",
                    "Q": "pagedown",
                    "S": "delete",
                }
                return especiais.get(self.msvcrt.getwch(), "")
            if tecla == "\r":
                return "enter"
            if tecla == "\x08":
                return "back"
            if tecla == "\x1b":
                return "esc"
            return tecla

        char = sys.stdin.read(1)
        if char == "\n":
            return "enter"
        if char in ("\x7f", "\b"):
            return "back"
        if char == "\x1b":
            proximo = sys.stdin.read(1)
            if proximo != "[":
                return "esc"
            codigo = sys.stdin.read(1)
            mapa = {
                "A": "up",
                "B": "down",
                "C": "right",
                "D": "left",
                "H": "home",
                "F": "end",
            }
            if codigo in ("5", "6"):
                sys.stdin.read(1)
                return "pageup" if codigo == "5" else "pagedown"
            return mapa.get(codigo, "")
        return char


class ExploradorTUI:
    def __init__(self):
        self.caminho_atual = None
        self.historico = []
        self.todas_entradas = []
        self.entradas = []
        self.selecionado = 0
        self.topo = 0
        self.status = "Enter abre | Backspace volta | r recarrega | q sai"
        self.erro = ""
        self.filtro = ""
        self.modo_resultados_busca = False
        self.modo_prompt = None
        self.buffer_prompt = ""

    @property
    def titulo(self):
        return "Discos disponiveis" if self.caminho_atual is None else self.caminho_atual

    def carregar(self, manter_selecao=False):
        anterior = self.entradas[self.selecionado].path if manter_selecao and self.entradas else None

        try:
            self.todas_entradas = listar_discos() if self.caminho_atual is None else listar_conteudo(self.caminho_atual)
            self.erro = ""
        except PermissionError:
            self.todas_entradas = []
            self.erro = "Permissao negada."
        except FileNotFoundError:
            self.todas_entradas = []
            self.erro = "Caminho nao encontrado."
        except OSError as exc:
            self.todas_entradas = []
            self.erro = f"Erro: {exc}"

        if not manter_selecao:
            self.filtro = ""
            self.modo_resultados_busca = False

        self.aplicar_filtro()

        if anterior:
            for indice, entrada in enumerate(self.entradas):
                if entrada.path == anterior:
                    self.selecionado = indice
                    break
            else:
                self.selecionado = min(self.selecionado, max(len(self.entradas) - 1, 0))
        else:
            self.selecionado = 0

        self.topo = 0

    def aplicar_filtro(self):
        if self.filtro:
            termo = self.filtro.lower()
            self.entradas = [entrada for entrada in self.todas_entradas if termo in entrada.name.lower()]
        else:
            self.entradas = list(self.todas_entradas)

    def desenhar(self):
        largura, altura = shutil.get_terminal_size((100, 30))
        area_lista = max(1, altura - 6)

        self.ajustar_scroll(area_lista)
        limpar_terminal()

        mover_cursor(1, 1)
        print(linha_cheia(f" File Explorer TUI  {self.titulo}", largura, f"{BOLD}{CYAN}"))
        print(linha_cheia(" Tipo     Tamanho      Modificado         Nome", largura, DIM))

        if not self.entradas:
            mensagem = self.erro or "Nenhuma entrada encontrada."
            linhas_vazias = area_lista // 2
            for _ in range(linhas_vazias):
                print(" " * largura)
            print(linha_cheia(f"  {mensagem}", largura, RED if self.erro else YELLOW))
            for _ in range(area_lista - linhas_vazias - 1):
                print(" " * largura)
        else:
            visiveis = self.entradas[self.topo : self.topo + area_lista]
            for offset, entrada in enumerate(visiveis):
                indice = self.topo + offset
                selecionada = indice == self.selecionado
                icone = "[D]" if entrada.kind in ("Pasta", "Drive", "Raiz") else "   "
                nome = f"{icone} {entrada.name}"
                linha = f" {entrada.kind:<8} {entrada.size:<12} {entrada.modified:<17} {nome}"
                estilo = REVERSE if selecionada else (GREEN if entrada.kind in ("Pasta", "Drive", "Raiz") else "")
                print(linha_cheia(linha, largura, estilo))

            for _ in range(area_lista - len(visiveis)):
                print(" " * largura)

        posicao = "0/0" if not self.entradas else f"{self.selecionado + 1}/{len(self.entradas)}"
        filtro = f" | filtro: {self.filtro}" if self.filtro else ""
        busca = " | resultados de busca" if self.modo_resultados_busca else ""
        print(linha_cheia(f" {posicao}  {self.status}{filtro}{busca}", largura, DIM))

        if self.modo_prompt:
            prefixo = "/" if self.modo_prompt == "filtro" else ":"
            print(linha_cheia(f" {prefixo}{self.buffer_prompt}", largura, BOLD))
        else:
            print(linha_cheia(" Setas/jk move | Enter abre | / filtra | : comandos | Backspace volta | r reload | q/Esc sai", largura, BOLD))
        sys.stdout.flush()

    def ajustar_scroll(self, area_lista):
        if self.selecionado < self.topo:
            self.topo = self.selecionado
        elif self.selecionado >= self.topo + area_lista:
            self.topo = self.selecionado - area_lista + 1
        self.topo = max(0, min(self.topo, max(len(self.entradas) - area_lista, 0)))

    def mover(self, delta):
        if not self.entradas:
            return
        self.selecionado = max(0, min(self.selecionado + delta, len(self.entradas) - 1))

    def abrir_selecionado(self):
        if not self.entradas:
            return

        entrada = self.entradas[self.selecionado]
        if entrada.kind in ("Drive", "Raiz", "Pasta"):
            self.caminho_atual = entrada.path
            self.historico.append(entrada.path)
            self.status = f"Entrando em {entrada.path}"
            self.carregar()
            return

        try:
            abrir_arquivo(entrada.path)
            self.status = f"Abrindo {entrada.name}"
        except OSError as exc:
            self.status = f"Nao foi possivel abrir: {exc}"

    def voltar(self):
        if self.modo_resultados_busca:
            self.status = "Saindo dos resultados de busca"
            self.carregar()
            return

        if self.caminho_atual is None:
            return

        if len(self.historico) > 1:
            self.historico.pop()
            self.caminho_atual = self.historico[-1]
            self.status = f"Voltando para {self.caminho_atual}"
        else:
            self.historico.clear()
            self.caminho_atual = None
            self.status = "Voltando para a lista de discos"

        self.carregar()

    def iniciar_prompt(self, modo):
        self.modo_prompt = modo
        self.buffer_prompt = self.filtro if modo == "filtro" else ""

    def cancelar_prompt(self):
        self.modo_prompt = None
        self.buffer_prompt = ""
        self.status = "Comando cancelado"

    def processar_prompt(self, tecla):
        if tecla == "esc":
            self.cancelar_prompt()
            return
        if tecla == "back":
            self.buffer_prompt = self.buffer_prompt[:-1]
            return
        if tecla != "enter":
            if len(tecla) == 1 and tecla >= " ":
                self.buffer_prompt += tecla
            return

        texto = self.buffer_prompt.strip()
        modo = self.modo_prompt
        self.modo_prompt = None
        self.buffer_prompt = ""

        if modo == "filtro":
            self.filtro = texto
            self.aplicar_filtro()
            self.selecionado = 0
            self.topo = 0
            self.status = f"Filtro aplicado: {texto}" if texto else "Filtro limpo"
            return

        self.executar_comando(texto)

    def executar_comando(self, texto):
        if not texto:
            self.status = "Comandos: busca <texto>, explorer, cd <pasta>, limpar, drives, abrir, reload, sair, ?"
            return

        partes = texto.split(maxsplit=1)
        comando = partes[0].lower()
        argumento = partes[1].strip() if len(partes) > 1 else ""

        if comando in ("?", "help", "ajuda"):
            self.status = "Comandos: / filtra | :busca nome | :explorer | :cd caminho | :limpar | :drives | :abrir | :sair"
        elif comando in ("sair", "quit", "q", "exit"):
            raise SystemExit
        elif comando in ("reload", "recarregar", "r"):
            self.status = "Recarregado"
            self.carregar(manter_selecao=True)
        elif comando in ("limpar", "clear"):
            self.filtro = ""
            self.modo_resultados_busca = False
            self.carregar()
            self.status = "Filtro/resultados limpos"
        elif comando in ("drives", "discos"):
            self.caminho_atual = None
            self.historico.clear()
            self.status = "Lista de discos"
            self.carregar()
        elif comando in ("abrir", "open"):
            self.abrir_selecionado()
        elif comando in ("explorer", "explorar"):
            alvo = argumento or self.caminho_atual or (self.entradas[self.selecionado].path if self.entradas else os.getcwd())
            if os.path.isfile(alvo):
                alvo = os.path.dirname(alvo)
            abrir_no_explorer(alvo)
            self.status = f"Abrindo Explorer em {alvo}"
        elif comando == "cd":
            base = self.caminho_atual or os.getcwd()
            destino = resolver_caminho(base, argumento)
            if os.path.isdir(destino):
                self.caminho_atual = destino
                self.historico.append(destino)
                self.status = f"Entrando em {destino}"
                self.carregar()
            else:
                self.status = f"Pasta nao encontrada: {destino}"
        elif comando in ("busca", "buscar", "find", "search", "procurar"):
            if self.caminho_atual is None:
                self.status = "Entre em um disco/pasta antes de buscar"
                return
            if not argumento:
                self.status = "Uso: :busca texto"
                return
            self.status = f"Buscando por {argumento}..."
            self.desenhar()
            self.todas_entradas = buscar_recursivo(self.caminho_atual, argumento)
            self.filtro = ""
            self.modo_resultados_busca = True
            self.aplicar_filtro()
            self.selecionado = 0
            self.topo = 0
            self.status = f"{len(self.entradas)} resultado(s) para {argumento}"
        else:
            self.status = f"Comando desconhecido: {comando}. Use :?"

    def executar(self):
        habilitar_ansi_no_windows()
        self.carregar()

        with Teclado() as teclado:
            esconder_cursor()
            try:
                while True:
                    self.desenhar()
                    tecla = teclado.ler()

                    if self.modo_prompt:
                        self.processar_prompt(tecla)
                        continue

                    if tecla in ("q", "Q", "esc"):
                        break
                    if tecla in ("up", "k", "K"):
                        self.mover(-1)
                    elif tecla in ("down", "j", "J"):
                        self.mover(1)
                    elif tecla == "pageup":
                        self.mover(-10)
                    elif tecla == "pagedown":
                        self.mover(10)
                    elif tecla == "home":
                        self.selecionado = 0
                    elif tecla == "end":
                        self.selecionado = max(len(self.entradas) - 1, 0)
                    elif tecla in ("enter", "right", "l", "L"):
                        self.abrir_selecionado()
                    elif tecla in ("back", "left", "h", "H"):
                        self.voltar()
                    elif tecla == "/":
                        self.iniciar_prompt("filtro")
                    elif tecla == ":":
                        self.iniciar_prompt("comando")
                    elif tecla in ("r", "R"):
                        self.status = "Recarregado"
                        self.carregar(manter_selecao=True)
            except SystemExit:
                pass
            finally:
                mostrar_cursor()
                limpar_terminal()
                print("Encerrando o gerenciador de arquivos. Ate mais!")


def explorador_de_arquivos_master():
    ExploradorTUI().executar()


if __name__ == "__main__":
    explorador_de_arquivos_master()
