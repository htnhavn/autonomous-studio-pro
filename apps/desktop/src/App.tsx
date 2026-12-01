/**
 * @file App.tsx
 * @description Root application entry connecting the Sidecar WebSocket bridge and StudioWorkspace.
 */

import React from 'react';
import { StudioWorkspace } from './components/layout/StudioWorkspace';
import { useSidecarSocket } from './hooks/useSidecarSocket';

export const App: React.FC = () => {
  useSidecarSocket();
  return <StudioWorkspace />;
};
