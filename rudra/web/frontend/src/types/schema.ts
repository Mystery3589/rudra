export interface ParamSchema {
  name: string;
  is_argument: boolean;
  is_flag: boolean;
  flags: string[];
  type: 'bool' | 'int' | 'float' | 'choice' | 'path' | 'string';
  choices: string[] | null;
  required: boolean;
  default: any;
  help: string;
}

export interface CommandSchema {
  name: string;
  full_path: string[];
  command_str: string;
  help: string;
  params: ParamSchema[];
}

export interface SchemaData {
  groups: Record<string, CommandSchema[]>;
  group_names: string[];
}

export interface SystemStatus {
  os: string;
  platform_release: string;
  machine: string;
  has_nopasswd_sudo: boolean;
  is_local: boolean;
  auth_required: boolean;
}

export interface SystemStats {
  hostname: string;
  os: string;
  kernel: string;
  uptime: string;
  cpu_load: number[];
  cpu_count: number;
  ram: {
    total_mb: number;
    used_mb: number;
    available_mb: number;
    pct: number;
  };
  disk: {
    total_gb: number;
    used_gb: number;
    free_gb: number;
    pct: number;
  };
  backends: string[];
}

export interface SystemService {
  unit: string;
  active: boolean;
  state: string;
  desc: string;
}

export interface SecurityOverview {
  firewall: string;
  fail2ban: string;
  fail2ban_banned: number;
  apparmor: string;
}

export interface LabEnvironment {
  name: string;
  path: string;
  created_at: string;
  tier: string;
}

export interface OsintReport {
  filename: string;
  path: string;
  size_kb: number;
  modified: string;
  preview: string;
}

export interface HistoryRecord {
  id: string;
  command: string;
  args: string[];
  exit_code: number;
  duration_sec: number;
  timestamp: string;
  timestamp_epoch: number;
  output_snippet: string;
}

export type ThemeMode = 'theme-indigo' | 'theme-tokyo' | 'theme-cyberpunk' | 'theme-matrix';

