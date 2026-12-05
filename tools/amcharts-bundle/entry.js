// Bundles the amCharts 5 modules used by the dashboard into one browser script.
import * as am5 from "@amcharts/amcharts5";
import * as am5xy from "@amcharts/amcharts5/xy";
import * as am5percent from "@amcharts/amcharts5/percent";
import * as am5map from "@amcharts/amcharts5/map";
import am5themes_Animated from "@amcharts/amcharts5/themes/Animated";
import am5themes_Dark from "@amcharts/amcharts5/themes/Dark";
import am5themes_Responsive from "@amcharts/amcharts5/themes/Responsive";
import am5geodata_worldLow from "@amcharts/amcharts5-geodata/worldLow";
Object.assign(window, { am5, am5xy, am5percent, am5map, am5themes_Animated, am5themes_Dark, am5themes_Responsive, am5geodata_worldLow });
