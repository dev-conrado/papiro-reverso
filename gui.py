import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext
from config import DIR_PDFS, DIR_ANKI, DIR_MAPAS, DIR_AUDIO, DIR_TRANSCRICOES, BANCAS_DISPONIVEIS, BANCA_PADRAO
from downloader import obter_info_e_baixar_audio, sanitizar_nome
from transcriber import transcrever_audio
from ai_processor import gerar_analise_pedagogica
from pdf_builder import gerar_pdf_aula
from anki_exporter import exportar_para_anki
from mindmap_generator import gerar_mapa_mental_interativo

class AppAula2Concurso:
    def __init__(self, root):
        self.root = root
        self.root.title("Aula2Concurso - Gerador de Apostilas e Flashcards Anki")
        self.root.geometry("720x620")
        self.root.configure(bg="#F4F6F9")

        self.setup_ui()

    def setup_ui(self):
        # Cabecalho
        header_frame = tk.Frame(self.root, bg="#1B365D", height=70)
        header_frame.pack(fill="x")
        
        lbl_titulo = tk.Label(
            header_frame, 
            text="AULA2CONCURSO - IA PARA ESTUDOS & CONCURSOS", 
            font=("Helvetica", 14, "bold"), 
            fg="white", 
            bg="#1B365D"
        )
        lbl_titulo.pack(pady=(8, 2))

        lbl_sub = tk.Label(
            header_frame,
            text="Baixa video/playlist -> Transcreve -> Explica conceitos -> Gera PDF e Flashcards Anki (.apkg)",
            font=("Helvetica", 8),
            fg="#D0D7DE",
            bg="#1B365D"
        )
        lbl_sub.pack(pady=(0, 8))

        # Container Principal
        container = tk.Frame(self.root, bg="#F4F6F9", padx=20, pady=12)
        container.pack(fill="both", expand=True)

        # Campo Link YouTube
        lbl_link = tk.Label(container, text="1. Cole o link da Aula ou Playlist do YouTube:", font=("Helvetica", 10, "bold"), bg="#F4F6F9", fg="#24292F")
        lbl_link.pack(anchor="w")

        self.entry_url = tk.Entry(container, font=("Helvetica", 10), width=70)
        self.entry_url.pack(fill="x", pady=5)
        self.entry_url.insert(0, "https://www.youtube.com/watch?v=...")

        # Selecao de Banca
        lbl_banca = tk.Label(container, text="2. Selecione a Banca Examinadora:", font=("Helvetica", 10, "bold"), bg="#F4F6F9", fg="#24292F")
        lbl_banca.pack(anchor="w", pady=(8, 2))

        self.combo_banca = ttk.Combobox(container, values=BANCAS_DISPONIVEIS, state="readonly", font=("Helvetica", 10))
        self.combo_banca.set(BANCA_PADRAO)
        self.combo_banca.pack(fill="x", pady=4)

        # Botao Processar
        self.btn_iniciar = tk.Button(
            container, 
            text="Iniciar Pipeline Completo (Download + PDF + Anki)", 
            bg="#0969DA", 
            fg="white", 
            font=("Helvetica", 11, "bold"),
            relief="flat",
            padx=15,
            pady=8,
            command=self.iniciar_processamento_thread
        )
        self.btn_iniciar.pack(fill="x", pady=(10, 5))

        # Barra de Progresso
        self.progress = ttk.Progressbar(container, mode="indeterminate")
        self.progress.pack(fill="x", pady=4)

        # Log de Status
        lbl_log = tk.Label(container, text="Acompanhamento em tempo real:", font=("Helvetica", 9, "bold"), bg="#F4F6F9", fg="#57606A")
        lbl_log.pack(anchor="w", pady=(8, 2))

        self.log_area = scrolledtext.ScrolledText(container, height=10, font=("Consolas", 9), bg="#FFFFFF", fg="#24292F")
        self.log_area.pack(fill="both", expand=True)

        # Botoes inferiores
        bottom_frame = tk.Frame(container, bg="#F4F6F9")
        bottom_frame.pack(fill="x", pady=(10, 0))

        btn_abrir_pdfs = tk.Button(
            bottom_frame,
            text="Abrir Pasta dos PDFs",
            command=self.abrir_pasta_pdfs,
            bg="#E1E4E8",
            relief="flat",
            font=("Helvetica", 9, "bold")
        )
        btn_abrir_pdfs.pack(side="left", padx=(0, 10))

        btn_abrir_anki = tk.Button(
            bottom_frame,
            text="Abrir Pasta do Anki (.apkg)",
            command=self.abrir_pasta_anki,
            bg="#E1E4E8",
            relief="flat",
            font=("Helvetica", 9, "bold")
        )
        btn_abrir_anki.pack(side="left", padx=(0, 10))

        btn_abrir_mapas = tk.Button(
            bottom_frame,
            text="Abrir Mapas Mentais (HTML)",
            command=self.abrir_pasta_mapas,
            bg="#E1E4E8",
            relief="flat",
            font=("Helvetica", 9, "bold")
        )
        btn_abrir_mapas.pack(side="left")

    def log(self, mensagem: str):
        self.log_area.insert(tk.END, mensagem + "\n")
        self.log_area.see(tk.END)

    def abrir_pasta_pdfs(self):
        os.startfile(str(DIR_PDFS))

    def abrir_pasta_anki(self):
        os.startfile(str(DIR_ANKI))

    def abrir_pasta_mapas(self):
        os.startfile(str(DIR_MAPAS))

    def iniciar_processamento_thread(self):
        url = self.entry_url.get().strip()
        if not url or ("youtube.com" not in url and "youtu.be" not in url):
            messagebox.showwarning("Aviso", "Por favor, insira uma URL valida do YouTube.")
            return

        banca = self.combo_banca.get()

        self.btn_iniciar.config(state="disabled")
        self.progress.start(10)
        self.log_area.delete("1.0", tk.END)
        self.log(f"[Inicio] Pipeline iniciado com Banca: {banca}")

        threading.Thread(target=self.processar_pipeline, args=(url, banca), daemon=True).start()

    def processar_pipeline(self, url: str, banca: str):
        try:
            self.log(f"[1/4] Baixando audio com yt-dlp...")
            aulas = obter_info_e_baixar_audio(url)

            if not aulas:
                self.log("[Erro] Nenhuma aula identificada.")
                return

            self.log(f"[Info] Total de aulas encontradas: {len(aulas)}")

            for idx, aula in enumerate(aulas, 1):
                titulo = aula["titulo"]
                nome_limpo = sanitizar_nome(titulo)
                self.log(f"\n--- [{idx}/{len(aulas)}] {titulo} ---")
                
                audio_path = aula.get("caminho_audio")
                if not audio_path or not os.path.exists(audio_path):
                    self.log("[Aviso] Audio nao encontrado. Pulando...")
                    continue

                self.log("[2/4] Transcrevendo audio / extraindo legenda...")
                texto = transcrever_audio(audio_path, titulo)

                self.log(f"[3/4] Analisando conceitos e criando questoes no estilo {banca}...")
                dados = gerar_analise_pedagogica(texto, titulo, banca=banca)

                self.log("[4/4] Gerando PDF diagramado...")
                nome_pdf = f"Apostila_{nome_limpo}.pdf"
                pdf_path = gerar_pdf_aula(dados, nome_pdf)
                self.log(f"[Sucesso PDF] {nome_pdf}")

                self.log("[4/5] Gerando Flashcards para o Anki...")
                res_anki = exportar_para_anki(dados, f"Flashcards_{nome_limpo}")
                self.log(f"[Sucesso Anki] {res_anki['total_cards']} cards criados em: {res_anki['apkg']}")

                self.log("[5/5] Gerando Mapa Mental Interativo...")
                caminho_mapa = gerar_mapa_mental_interativo(dados, f"MapaMental_{nome_limpo}.html")
                self.log(f"[Sucesso Mapa Mental] {caminho_mapa}")

            self.log("\n[FIM] Todos os PDFs, Flashcards e Mapas Mentais foram gerados com sucesso!")
            messagebox.showinfo("Sucesso", "Todas as apostilas em PDF, Baralhos Anki e Mapas Mentais foram criados!")

        except Exception as e:
            self.log(f"\n[Erro fatal] {e}")
            messagebox.showerror("Erro", f"Ocorreu uma falha: {e}")
        finally:
            self.progress.stop()
            self.btn_iniciar.config(state="normal")

def main():
    root = tk.Tk()
    app = AppAula2Concurso(root)
    root.mainloop()

if __name__ == "__main__":
    main()
