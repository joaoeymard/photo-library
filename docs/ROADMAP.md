# Evolução depois da v0.1

1. Validar em uma cópia de acervo real: ExifTool JPEG/HEIC/PNG, importação de metadados de outros programas, Windows e discos externos.
2. Robustez: locking interprocessos, journal transacional de operações de arquivo e recuperação automática, backup e manifest, sincronização após movimentos.
3. Escala: testes 10k/100k fotos, consulta FTS5, cache/limpeza de miniaturas, índice de similares persistente e processamento retomável.
4. Curadoria: tags hierárquicas e aliases, ações de lote no painel, rejeições persistentes, classificação com feedback, zoom da foto, qualidade refinada.
5. IA: OpenCLIP validado com dataset de teste e checkpoint versionado externamente, OCR local, eventos por EXIF/GPS, reconhecimento facial local opt-in.
6. Novos formatos: RAW, vídeos, mapa e visualização cronológica.
7. Empacotamento: setup Windows/macOS/Linux, CI e migrações versionadas.

Regra: não aumentar a automação destrutiva antes da recuperação e da auditoria.
