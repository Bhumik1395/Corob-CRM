import ReactECharts from "echarts-for-react";
import { COLORS, TOOLTIP } from "../../lib/palette";

export interface TrendPoint {
    label: string;
    value: number;
}

/** One bar chart for both the monthly and weekly PM views. */
export function PmTrendChart({
    data,
    seriesName = "PMs",
    height = 250,
}: {
    data: TrendPoint[];
    seriesName?: string;
    height?: number;
}) {
    const option = {
        grid: { left: 40, right: 8, top: 22, bottom: 28 },
        tooltip: { ...TOOLTIP, trigger: "axis", axisPointer: { type: "shadow", shadowStyle: { color: "rgba(141,228,28,0.12)" } } },
        xAxis: {
            type: "category",
            data: data.map((d) => d.label),
            axisLine: { lineStyle: { color: COLORS.grid } },
            axisTick: { show: false },
            axisLabel: { fontSize: 11, color: COLORS.muted, rotate: data.length > 10 ? 45 : 0 },
        },
        yAxis: {
            type: "value",
            axisLabel: { fontSize: 11, color: COLORS.muted },
            splitLine: { lineStyle: { color: COLORS.grid, type: "dashed" } },
        },
        series: [
            {
                name: seriesName,
                type: "bar",
                data: data.map((d) => d.value),
                barMaxWidth: 34,
                itemStyle: { color: COLORS.green, borderRadius: [8, 8, 0, 0] },
                emphasis: { itemStyle: { color: COLORS.lime } },
                label: { show: true, position: "top", fontSize: 11, color: COLORS.ink },
            },
        ],
    };
    return <ReactECharts option={option} style={{ height }} />;
}