/**
 * @file useSidecarSocket.ts
 * @description Clean sidecar health polling + WebSocket bridge routing inbound
 * EXECUTE_COMMAND / BATCH_COMMANDS directly through the unified Zustand Command Gateway.
 */

import { useEffect, useRef } from 'react';
import { getSidecarBaseUrl, sidecarClient } from '../api/sidecarClient';
import { useStudioStore } from '../store/useStudioStore';
import type { TimelineCommand } from '../types/studio';

export function useSidecarSocket(): void {
  const executeCommand = useStudioStore((s) => s.executeCommand);
  const setSidecarStatus = useStudioStore((s) => s.setSidecarStatus);
  const setMediaLibrary = useStudioStore((s) => s.setMediaLibrary);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let active = true;
    let reconnectTimer: ReturnType<typeof setTimeout> | null = null;

    const refreshFromSidecar = async () => {
      try {
        const health = await sidecarClient.getHealth();
        if (!active) return;
        setSidecarStatus(health.status === 'online' || health.status === 'degraded', health.capabilities);
        const assets = await sidecarClient.listMedia();
        if (active) setMediaLibrary(assets);
      } catch {
        if (active) setSidecarStatus(false, null);
      }
    };

    void refreshFromSidecar();
    const healthTimer = setInterval(() => {
      void refreshFromSidecar();
    }, 6000);

    const connectWs = () => {
      if (!active) return;
      const wsBase = getSidecarBaseUrl().replace(/^http/, 'ws');
      try {
        const ws = new WebSocket(`${wsBase}/ws/studio`);
        wsRef.current = ws;

        ws.onopen = () => {
          void refreshFromSidecar();
        };

        ws.onmessage = (evt) => {
          try {
            const msg = JSON.parse(String(evt.data));
            const kind = String(msg?.type || msg?.eventType || '').toUpperCase();
            if (kind === 'EXECUTE_COMMAND' && msg.command) {
              executeCommand(msg.command as TimelineCommand, { label: 'WS Agent Command' });
            } else if (kind === 'BATCH_COMMANDS' && Array.isArray(msg.commands)) {
              executeCommand(
                { type: 'BATCH_COMMANDS', commands: msg.commands as TimelineCommand[] },
                { label: 'WS Batch Command' }
              );
            }
          } catch {
            // ignore malformed frame
          }
        };

        ws.onclose = () => {
          wsRef.current = null;
          if (active) {
            reconnectTimer = setTimeout(connectWs, 3500);
          }
        };

        ws.onerror = () => {
          ws.close();
        };
      } catch {
        if (active) {
          reconnectTimer = setTimeout(connectWs, 4000);
        }
      }
    };

    connectWs();

    return () => {
      active = false;
      clearInterval(healthTimer);
      if (reconnectTimer) clearTimeout(reconnectTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [executeCommand, setMediaLibrary, setSidecarStatus]);
}
