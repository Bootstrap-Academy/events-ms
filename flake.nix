{
  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    pyproject-nix = {
      url = "github:pyproject-nix/pyproject.nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    uv2nix = {
      url = "github:pyproject-nix/uv2nix";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    pyproject-build-systems = {
      url = "github:pyproject-nix/build-system-pkgs";
      inputs.pyproject-nix.follows = "pyproject-nix";
      inputs.uv2nix.follows = "uv2nix";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = {
    self,
    nixpkgs,
    pyproject-nix,
    uv2nix,
    pyproject-build-systems,
    ...
  }: let
    defaultSystems = [
      "x86_64-linux"
      "x86_64-darwin"
      "aarch64-linux"
      "aarch64-darwin"
    ];
    eachDefaultSystem = f:
      builtins.listToAttrs (map (system: {
          name = system;
          value = f system;
        })
        defaultSystems);
  in {
    packages = eachDefaultSystem (system: let
      pkgs = nixpkgs.legacyPackages.${system};
      inherit (pkgs) lib;

      workspace = uv2nix.lib.workspace.loadWorkspace {workspaceRoot = ./.;};
      pythonSet =
        (pkgs.callPackage pyproject-nix.build.packages {python = pkgs.python313;}).overrideScope
        (lib.composeManyExtensions [
          pyproject-build-systems.overlays.wheel
          (workspace.mkPyprojectOverlay {sourcePreference = "wheel";})
          (final: prev: {
            # SQLAlchemy 1.4 has no wheels for Python 3.13 and builds from its sdist.
            sqlalchemy = prev.sqlalchemy.overrideAttrs (old: {
              nativeBuildInputs = (old.nativeBuildInputs or []) ++ final.resolveBuildSystem {setuptools = [];};
            });
          })
        ]);
      venv = pythonSet.mkVirtualEnv "events-ms-env" workspace.deps.default;
      inherit (pkgs.callPackages pyproject-nix.build.util {}) mkApplication;
    in {
      # Only the entry points of the service (api, alembic, sweep-deleted-users).
      default = mkApplication {
        inherit venv;
        package = pythonSet.events-ms;
      };
    });

    nixosModules.default = {
      config,
      lib,
      pkgs,
      ...
    }: let
      settingsFormat = pkgs.formats.keyValue {};
    in {
      options.academy.backend.events = with lib; {
        enable = mkEnableOption "Bootstrap Academy Events Microservice";
        environmentFiles = mkOption {
          type = types.listOf types.path;
        };
        settings = mkOption {
          inherit (settingsFormat) type;
        };
        sweepDeletedUsers = {
          enable = mkEnableOption "periodic deletion of the data of users that no longer exist";
          interval = mkOption {
            type = types.str;
            default = "daily";
          };
          randomizedDelay = mkOption {
            type = types.str;
            default = "5m";
          };
        };
      };

      config = let
        cfg = config.academy.backend.events;
        serviceConfig = {
          User = "academy-events";
          Group = "academy-events";
          DynamicUser = true;
          EnvironmentFile = cfg.environmentFiles ++ [(settingsFormat.generate "config" cfg.settings)];
        };
      in
        lib.mkIf cfg.enable {
          systemd.services =
            {
              academy-events = {
                wantedBy = ["multi-user.target"];
                inherit serviceConfig;
                preStart = ''
                  cd ${lib.fileset.toSource {
                    root = ./.;
                    fileset = lib.fileset.unions [
                      ./alembic
                      ./alembic.ini
                    ];
                  }}
                  ${self.packages.${pkgs.system}.default}/bin/alembic upgrade head
                '';
                script = ''
                  ${self.packages.${pkgs.system}.default}/bin/api
                '';
              };
            }
            // lib.optionalAttrs cfg.sweepDeletedUsers.enable {
              academy-events-sweep-deleted-users = {
                serviceConfig = serviceConfig // {Type = "oneshot";};
                script = ''
                  ${self.packages.${pkgs.system}.default}/bin/sweep-deleted-users
                '';
              };
            };

          systemd.timers = lib.optionalAttrs cfg.sweepDeletedUsers.enable {
            academy-events-sweep-deleted-users = {
              wantedBy = ["timers.target"];
              timerConfig = {
                OnCalendar = cfg.sweepDeletedUsers.interval;
                RandomizedDelaySec = cfg.sweepDeletedUsers.randomizedDelay;
                Persistent = true;
              };
            };
          };
        };
    };

    devShells = eachDefaultSystem (system: let
      pkgs = import nixpkgs {inherit system;};
    in {
      default = pkgs.mkShell {
        packages = with pkgs; [
          python313
          uv
          poethepoet
          pyright
        ];
        # Use the Python of this shell instead of a downloaded one.
        env.UV_PYTHON_DOWNLOADS = "never";
        shellHook = ''
          poe setup
          source .venv/bin/activate
        '';
      };
    });
  };
}
