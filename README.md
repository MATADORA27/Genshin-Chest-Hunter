# Genshin-Chest-Hunter
- name: Install build tools
        run: python -m pip install --upgrade pip pyinstaller
      - name: Build standalone EXE
        run: pyinstaller --noconfirm --clean --onefile --windowed --name Genshin_Chest_Hunter app.py
      - name: Package
        run: |
          New-Item -ItemType Directory -Force -Path release
          Copy-Item dist/Genshin_Chest_Hunter.exe release/
          Copy-Item README_RU.txt release/
          Compress-Archive -Path release/* -DestinationPath Genshin_Chest_Hunter_Windows.zip -Force
      - name: Upload executable
        uses: actions/upload-artifact@v4
        with:
          name: Genshin_Chest_Hunter_Windows
          path: Genshin_Chest_Hunter_Windows.zip
          retention-days: 30
