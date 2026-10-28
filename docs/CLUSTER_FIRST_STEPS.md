# First steps on the SciTech cluster

The goal is to find out exactly what hardware and software we have, without running anything heavy on the
login node. Replace `<user>` and `<login-host>` with your credentials. Commands run in Windows PowerShell
unless marked "on cluster".

## 1. Log in
```powershell
ssh <user>@<login-host>
```
If you have no SSH key yet: `ssh-keygen -t ed25519` (on Windows), then copy the key to the cluster with
`type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh <user>@<login-host> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"`.

## 2. Copy the probe scripts to the cluster
From the project folder on your PC:
```powershell
scp env/probe_login.sh slurm/probe_node.sbatch <user>@<login-host>:~/
```

## 3. Run the login probe (on cluster). It is light and safe on the login node
```bash
bash ~/probe_login.sh > ~/probe_login.txt 2>&1
```

## 4. Run the compute-node probes (on cluster)
```bash
sinfo            # note the partition names. If the GPU partition isn't called "gpu", use the real name below
sbatch ~/probe_node.sbatch
sbatch --partition=gpu --gres=gpu:1 ~/probe_node.sbatch
squeue --me      # wait until both jobs have disappeared from the list
ls ~/probe_node_*.out
```
If a job is rejected (for example "invalid partition"), copy the exact error message for me.

## 5. Bring the results back
```powershell
mkdir env/scitech
scp "<user>@<login-host>:~/probe_*" env/scitech/
```
Then tell me, and I'll read the files directly.

## 6. (Later) GitHub access from the cluster
The repo is private, so the cluster needs a key to clone it (on cluster):
```bash
ssh-keygen -t ed25519 -C "scitech"     # press Enter through the prompts
cat ~/.ssh/id_ed25519.pub
```
Add that key on GitHub → repo **Settings → Deploy keys** (read-only is enough), then
`git clone git@github.com:christophrrrrr/HPC-Trading-Agent.git`.
