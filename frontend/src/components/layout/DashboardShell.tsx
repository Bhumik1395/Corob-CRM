import { Gauge, Hammer, PhoneCall, Printer, Trophy, UploadCloud, UserCog, Wrench } from "lucide-react";
import { FocusFilterProvider } from "../../context/FocusFilterContext";
import { useAuth } from "../../auth/AuthContext";
import AppLayout from "./AppLayout";
import type { NavItem } from "./AppLayout";

const employeeNavItems: NavItem[] = [
    { to: "/dashboard/focus", label: "Service Calls", icon: PhoneCall },
    { to: "/dashboard/pm", label: "Preventive Measure", icon: Wrench, end: true },
    { to: "/dashboard/installation", label: "Installation", icon: Hammer },
    { to: "/dashboard/point-table", label: "Point Table", icon: Trophy },
    { to: "/dashboard/machine-ownership", label: "Machine Ownership", icon: UserCog },
    { to: "/dashboard/utilization", label: "Engineer Utilization", icon: Gauge },
    { to: "/dashboard/pm/print", label: "Print Docs", icon: Printer },
];

const adminUploadItem: NavItem = { to: "/dashboard/upload", label: "Upload Data", icon: UploadCloud };

function DashboardShellInner() {
    const { username, roles, logout, features } = useAuth();
    const isAdmin = roles.includes("admin");
    const roleLabel = isAdmin ? "Admin" : roles.includes("corob_employee") ? "Corob Employee" : "";

    const navItems = (isAdmin && features?.excel_upload)
        ? [...employeeNavItems, adminUploadItem]
        : employeeNavItems;

    return (
        <AppLayout
            navItems={navItems}
            username={username}
            roleLabel={roleLabel}
            onSignOut={logout}
        />
    );
}

export default function DashboardShell() {
    return (
        <FocusFilterProvider>
            <DashboardShellInner />
        </FocusFilterProvider>
    );
}