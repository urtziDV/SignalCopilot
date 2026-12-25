export type MutingPhase = 'waiting' | 'muting1' | 'muting2' | 'active' | 'completed' | 'fault';

export type MutingFault =
  | 'none'
  | 'm2-first'
  | 'm1-released-early'
  | 'barrier-without-sequence'
  | 'timeout';

export interface MutingInputs {
  /** Muting 1 (fotocélula aguas arriba) cortada. */
  beam1: boolean;
  /** Muting 2 (fotocélula más cercana a la barrera) cortada. */
  beam2: boolean;
  /** Barrera de seguridad cortada. */
  barrier: boolean;
}

export interface MutingMachineState {
  phase: MutingPhase;
  fault: MutingFault;
  /** Tiempo de inicio de la secuencia (Muting 1 cortada). */
  sequenceStart: number | null;
  /** Tiempo en el que la barrera queda muteada. */
  mutingStart: number | null;
  /** Duración de la secuencia Muting 1 → barrera, en ms. */
  sequenceMs: number | null;
  /** Estado de la salida de seguridad (OSSD). */
  ossd: boolean;
}

export const IDLE_MUTING_STATE: MutingMachineState = {
  phase: 'waiting',
  fault: 'none',
  sequenceStart: null,
  mutingStart: null,
  sequenceMs: null,
  ossd: true,
};

export function resetMutingState(): MutingMachineState {
  return { ...IDLE_MUTING_STATE };
}

function faulted(state: MutingMachineState, fault: MutingFault, inputs: MutingInputs): MutingMachineState {
  return {
    ...state,
    phase: 'fault',
    fault,
    ossd: inputs.barrier ? false : state.ossd,
  };
}

/**
 * Máquina de estados de muting secuencial.
 *
 * Secuencia válida: Muting 1 → Muting 2 → barrera.
 * La salida OSSD permanece activa durante el muting; si la barrera se corta
 * sin la secuencia completa, se desactiva.
 */
export function stepMuting(
  state: MutingMachineState,
  inputs: MutingInputs,
  now: number,
  timeoutMs: number,
  mutingEnabled = true,
): MutingMachineState {
  if (state.phase === 'fault') {
    return { ...state, ossd: inputs.barrier ? false : state.ossd };
  }

  if (!mutingEnabled) {
    // Las fotocélulas no están en la zona válida: no pueden habilitar el muting.
    if (inputs.barrier) {
      return faulted(state, 'barrier-without-sequence', inputs);
    }
    return { ...state, phase: 'waiting', fault: 'none', sequenceStart: null, mutingStart: null, sequenceMs: null, ossd: true };
  }

  const ossd = inputs.barrier ? state.phase === 'active' : true;

  switch (state.phase) {
    case 'waiting': {
      if (inputs.beam2 && !inputs.beam1) {
        return faulted({ ...state, ossd }, 'm2-first', inputs);
      }
      if (inputs.barrier && !(inputs.beam1 && inputs.beam2)) {
        return faulted({ ...state, ossd }, 'barrier-without-sequence', inputs);
      }
      if (inputs.beam1) {
        return {
          ...state,
          phase: 'muting1',
          fault: 'none',
          sequenceStart: now,
          mutingStart: null,
          sequenceMs: null,
          ossd,
        };
      }
      return { ...state, ossd };
    }

    case 'muting1': {
      if (inputs.barrier && !(inputs.beam1 && inputs.beam2)) {
        return faulted({ ...state, ossd }, 'barrier-without-sequence', inputs);
      }
      if (!inputs.beam1) {
        return faulted({ ...state, ossd }, 'm1-released-early', inputs);
      }
      if (inputs.beam2) {
        return { ...state, phase: 'muting2', ossd };
      }
      return { ...state, ossd };
    }

    case 'muting2': {
      if (!inputs.beam1) {
        return faulted({ ...state, ossd }, 'm1-released-early', inputs);
      }
      if (!inputs.beam2) {
        // La segunda fotocélula se libera antes de que llegue la barrera.
        return faulted({ ...state, ossd }, 'm1-released-early', inputs);
      }
      if (inputs.barrier) {
        return {
          ...state,
          phase: 'active',
          fault: 'none',
          mutingStart: now,
          sequenceMs: state.sequenceStart === null ? null : Math.max(0, now - state.sequenceStart),
          ossd: true,
        };
      }
      return { ...state, ossd };
    }

    case 'active': {
      if (inputs.barrier) {
        if (state.mutingStart !== null && now - state.mutingStart > timeoutMs) {
          return faulted({ ...state, ossd: false }, 'timeout', inputs);
        }
        return { ...state, ossd: true };
      }
      return { ...state, phase: 'completed', ossd: true };
    }

    case 'completed': {
      if (!inputs.barrier && !inputs.beam1 && !inputs.beam2) {
        return { ...IDLE_MUTING_STATE };
      }
      return { ...state, ossd: true };
    }
  }
}

export function mutingFaultLabel(fault: MutingFault): string {
  switch (fault) {
    case 'm2-first':
      return 'Fallo de secuencia: se ha cortado Muting 2 antes que Muting 1.';
    case 'm1-released-early':
      return 'Fallo de secuencia: Muting 1 se ha liberado antes de tiempo.';
    case 'barrier-without-sequence':
      return 'Fallo: la barrera se ha cortado sin la secuencia completa de muting.';
    case 'timeout':
      return 'Fallo: timeout de muting superado.';
    default:
      return '';
  }
}
