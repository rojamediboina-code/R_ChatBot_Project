interface GoogleCredentialResponse {
  credential: string;
}

interface GoogleAccountsIdApi {
  initialize(config: {
    client_id: string;
    callback: (response: GoogleCredentialResponse) => void;
  }): void;
  renderButton(parent: HTMLElement, options?: Record<string, unknown>): void;
  prompt(): void;
}

interface GoogleApi {
  accounts: {
    id: GoogleAccountsIdApi;
  };
}

interface Window {
  google?: GoogleApi;
}
