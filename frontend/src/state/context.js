import { createContext, useContext } from 'react'

export const WorkspaceContext = createContext(null)

export const AccountContext = createContext(null)

/** Who is logged in, and logging in and out. */
export const useAccount = () => useContext(AccountContext)

/** Session, datasets, conversation, pins and the actions on them. */
export const useWorkspace = () => useContext(WorkspaceContext)
