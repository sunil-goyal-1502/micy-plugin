# Micy ADO Token Helper - refreshes Bearer token for Azure DevOps API calls
# Usage: $token = & ~/.micy/get-token.ps1
az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv 2>$null
