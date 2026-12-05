# amCharts bundle

`app/static/vendor/amcharts5.bundle.js` is built from `entry.js` so the dashboard does not depend on a CDN.
It contains amCharts 5 (core, xy, percent, map, Animated/Dark/Responsive themes) and the worldLow map.

Rebuild (only needed to change versions):

    npm install @amcharts/amcharts5@5.21.5 @amcharts/amcharts5-geodata@5.1.6 esbuild@0.24.0
    npx esbuild entry.js --bundle --minify --format=iife --legal-comments=eof --outfile=../../app/static/vendor/amcharts5.bundle.js

amCharts 5 is used under its free license, which shows a small amCharts logo on each chart.
