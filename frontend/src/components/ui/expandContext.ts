import { createContext, useContext } from "react";

export const ExpandedContext = createContext(false);

export const useExpanded = () => useContext(ExpandedContext);

export function useChartHeight(normal: number): number | string {
    return useExpanded() ? "calc(100vh - 170px)" : normal;
}