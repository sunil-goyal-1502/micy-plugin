#!/bin/bash
# Micy ADO Token Helper - refreshes Bearer token for Azure DevOps API calls
# Usage: TOKEN=$(bash ~/.micy/get-token.sh)
az account get-access-token --resource 499b84ac-1321-427f-aa17-267ca6975798 --query accessToken -o tsv 2>/dev/null
