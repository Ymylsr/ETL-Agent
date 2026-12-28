<script setup lang="ts">
import { ref, watch, nextTick, onMounted, onBeforeUnmount } from "vue";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";
import type { Row } from "./api";
echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  CanvasRenderer,
]);
const props = defineProps<{ series: Row[] }>();
const node = ref<HTMLDivElement>();
let chart: echarts.ECharts | undefined;
function draw() {
  const rows = props.series.map((x) => x.snapshot);
  chart?.setOption({
    animation: false,
    color: ["#2865ee", "#ed9352"],
    grid: { left: 52, right: 46, top: 45, bottom: 28 },
    legend: { right: 12 },
    tooltip: { trigger: "axis" },
    xAxis: {
      type: "category",
      data: rows.map((x) => x.seconds + "s"),
      boundaryGap: false,
    },
    yAxis: [
      { type: "value", splitLine: { lineStyle: { color: "#eef1f8" } } },
      {
        type: "value",
        max: 100,
        axisLabel: { formatter: "{value}%" },
        splitLine: { show: false },
      },
    ],
    series: [
      {
        type: "line",
        name: "平均吞吐（行/s）",
        data: rows.map((x) => x.throughput),
        smooth: true,
        areaStyle: { opacity: 0.09 },
      },
      {
        type: "line",
        name: "拒绝率（%）",
        yAxisIndex: 1,
        data: rows.map((x) => +(x.reject * 100).toFixed(1)),
      },
    ],
  });
}
const resize = () => chart?.resize();
onMounted(async () => {
  await nextTick();
  chart = echarts.init(node.value!);
  draw();
  window.addEventListener("resize", resize);
});
watch(() => props.series, draw);
onBeforeUnmount(() => {
  chart?.dispose();
  window.removeEventListener("resize", resize);
});
</script>
<template><div ref="node" style="height: 235px; width: 100%"></div></template>
