# Book Reader OCR

Pliki są dystrybuowane lokalnie, aby rozpoznawanie skanów nie wymagało zewnętrznej usługi.

- Tesseract.js 6.0.1 i tesseract.js-core 6.1.2, licencja Apache-2.0.
- Modele `pol` i `eng` z `@tesseract.js-data` 1.0.0, wariant `4.0.0_best_int`, licencja Apache-2.0.
- Źródła i informacje o licencjach są dostępne w projektach [Tesseract.js](https://github.com/naptha/tesseract.js), [tesseract.js-core](https://github.com/naptha/tesseract.js-core) i [tessdata_best](https://github.com/tesseract-ocr/tessdata_best).

Wersja SIMD jest wybierana przez Tesseract.js, gdy obsługuje ją przeglądarka. W przeciwnym razie używany jest wariant LSTM bez SIMD.
